#!/usr/bin/env python3
"""Native assertion outcomes and bounded diagnostics vs isolated CPython."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RUSTC=os.environ.get("RUSTC","rustc")

def run(args,cwd,native=False):
    env=os.environ.copy()
    for k in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE"):
        env.pop(k,None)
    if native:
        env["PATH"]=""
    return sp.run(args,cwd=cwd,env=env,capture_output=True,timeout=120)

def checked(r):
    assert r.returncode==0,(r.args,r.stderr.decode(errors="replace")[-2000:])

def main():
    assert sys.version_info[:3]==(3,12,16)
    rng=random.Random(75)
    total=0
    observed=0
    prefix="import unittest as U\nfrom unittest import TestCase as T\n"
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        isolate=path/"isolated";isolate.mkdir()
        def build(src):
            inp.write_text(src,encoding="utf-8")
            checked(run([sys.executable,str(ROOT/'py2rust.py'),str(inp),"-o",str(output)],path))
            inp.unlink()
            assert str(path).encode() not in output.read_bytes()
        def compare(src,expected=None,bound=False,integer=False):
            nonlocal total,observed
            build(src)
            reference=run([sys.executable,"-I","-X","utf8","-c","exec(compile("+repr(src)+", 'test.py', 'exec'))"],isolate)
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True)
                assert actual.stdout==reference.stdout,(actual.stdout,reference.stdout)
                if expected is None:
                    checked(actual);checked(reference)
                    assert actual.stderr==reference.stderr==b""
                else:
                    assert actual.returncode==1 and expected in actual.stderr and b"test.py:" in actual.stderr,(actual.stderr,expected)
                    if bound:
                        checked(reference)
                    else:
                        assert reference.returncode==1 and b"AssertionError:" in reference.stderr
                        if integer:
                            assert expected in reference.stderr,(reference.stderr,expected)
                total+=1
                observed+=src.count(".assertEqual(")
        values=[0,1,-1,2**127-1,-2**127]+[rng.randint(-2**127,2**127-1) for _ in range(50)]
        strings=["","é","e\u0301","ёж","🐈","\0\n\r\t",chr(0x10ffff)]
        strings += ["".join(chr(i) for i in [rng.randrange(0x110000) for _ in range(12)] if not 0xd800<=i<=0xdfff) for _ in range(100)]
        lists=[[],[0],[1,-1],values[:5]]+[[rng.randint(-999,999) for _ in range(rng.randrange(10))] for _ in range(50)]
        # Generate explicit typed batches instead of relying on literal formatting.
        src=prefix+'''def tap(n: int)->int:
    print(n)
    return n
def text(s: str)->str:
    print("text")
    return s
T().assertEqual(tap(4),tap(4))
U.TestCase().assertEqual(text("ёж"),text("ёж"))
'''
        for name,seq in (("i",values),("s",strings),("lst",lists)):
            for x in seq:
                src+=f"{name}={x!r}\nT().assertEqual({name},{x!r})\n"
        compare(src+'print("ok")\n')
        compare(prefix+'''import heapq
def tap(x:int)->int:
    print(x)
    return x
a=[2,4]
b=a
T().assertEqual(a,b)
T().assertEqual(heapq.heappop(a),tap(2))
T().assertEqual(b,[4])
print("ok")
''')
        for a,b in [(0,1),(-2**127,2**127-1),(-10,10),(123,124)]:
            compare(prefix+f"print('before')\nT().assertEqual({a},{b})\nprint('unreachable')\n",
                    f"AssertionError: {a} != {b}".encode(),integer=True)
        for a,b,i in [("","x",0),("é","e\u0301",0),("🐈a","🐈b",1),("abc","abcd",3),("a\0","a\n",1)]:
            compare(prefix+f"T().assertEqual({a!r},{b!r})\n",
                    f"AssertionError: strings differ at character index {i} (lengths {len(a)} and {len(b)})".encode())
        for a,b,detail in [([], [1],"0 (lengths 0 and 1)"),([1,2],[1,3],"1: 2 != 3 (lengths 2 and 2)"),([1,2,3],[1,2],"2 (lengths 3 and 2)")]:
            compare(prefix+f"T().assertEqual({a!r},{b!r})\n",f"AssertionError: lists differ at index {detail}".encode())
        compare(prefix+"s="+repr("é"*32768)+"\nT().assertEqual(s,s)\n")
        compare(prefix+"s="+repr("é"*32768+"x")+"\nT().assertEqual(s,s)\n",b"unittest string exceeds 65536 UTF-8 bytes",True)
        compare(prefix+"a=[0"+",0"*4095+"]\nT().assertEqual(a,a)\n")
        compare(prefix+"a=[0"+",0"*4096+"]\nT().assertEqual(a,a)\n",b"unittest list exceeds 4096 items",True)
        rejects=["T()", "T('runTest').assertEqual(1,1)", "T().assertEqual()", "T().assertEqual(1)", "T().assertEqual(1,1,'msg')",
                 "T().assertEqual(first=1,second=1)", "T().assertEqual(1,1,msg='msg')", "T().assertEqual(1,True)", "T().assertEqual(True,True)",
                 "T().assertEqual(1,1.0)", "T().assertEqual(1.0,1.0)", "T().assertEqual(None,None)", "T().assertEqual(b'x',b'x')",
                 "T().assertEqual('1',1)", "T().assertEqual([1],(1,))", "T().assertEqual([True],[True])",
                 "T().assertEqual(*[1,1])","T().assertTrue(True)", "T().assertAlmostEqual(1,1)", "T().assertEqual",
                 "case=T()", "f=T().assertEqual", "print(T().assertEqual(1,1))","x=T().assertEqual(1,1)",
                 "from unittest import *","class C(T):\n    pass","from unittest import TestSuite","import unittest as print",
                 "from unittest import TestCase as int","open('marker','w')\nT().assertEqual(1,1)"]
        for statement in rejects:
            inp.write_text(prefix+statement+"\n",encoding="utf8")
            output.write_bytes(b"untouched")
            assert run([sys.executable,str(ROOT/'py2rust.py'),str(inp),"-o",str(output)],path).returncode!=0
            assert output.read_bytes()==b"untouched" and not (path/"marker").exists()
            output.unlink()
            assert run([sys.executable,str(ROOT/'py2rust.py'),str(inp),"-o",str(output)],path).returncode!=0 and not output.exists()
            out=run([sys.executable,str(ROOT/'py2rust.py'),str(inp)],path)
            assert out.returncode!=0 and not out.stdout
            total+=3
        print(f"PASS {total} cases; {observed} assertion observations across debug/-O")
if __name__=="__main__":
    main()
