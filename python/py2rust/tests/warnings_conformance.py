#!/usr/bin/env python3
"""Native warning header/filter semantics against isolated CPython 3.12.16."""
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
    for k in ("PYTHONWARNINGS","PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE"):
        env.pop(k,None)
    if native:
        env["PATH"]=""
    return sp.run(args,cwd=cwd,env=env,capture_output=True,timeout=120)

def checked(r):
    assert r.returncode==0,(r.args,r.stderr.decode(errors="replace")[-2000:])

def main():
    assert sys.version_info[:3]==(3,12,16)
    rng=random.Random(74)
    total=0
    cases=0
    imports="import warnings as W\nfrom warnings import warn as Notify, simplefilter as Filter\n"
    func="def send(s: str) -> None:\n    Notify(s, UserWarning)\n"
    alt="def other(s: str) -> None:\n    W.warn(s)\n"
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        isolate=path/"isolated";isolate.mkdir()
        def build(src):
            inp.write_text(src,encoding="utf-8")
            checked(run([sys.executable,str(ROOT/'py2rust.py'),str(inp),"-o",str(output)],path))
            inp.unlink()
            assert str(path).encode() not in output.read_bytes()
        def compare(src):
            nonlocal total,cases
            build(src)
            ref=run([sys.executable,"-I","-X","utf8","-c","exec(compile("+repr(src)+", 'test.py', 'exec'))"],isolate)
            checked(ref)
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True);checked(actual)
                assert actual.stdout==ref.stdout and actual.stderr==ref.stderr,(actual.stderr[:1000],ref.stderr[:1000])
                total+=1
                cases+=ref.stderr.count(b"UserWarning:")
        samples=["","x"," ","ёж 中文 🐈","\n\r\t\x00","e\u0301","\u200b\u2028\ufdd0","\U0010ffff"]
        samples += [chr(i) for i in range(256)]
        samples += ["".join(chr(i) for i in [rng.randrange(0x110000) for _ in range(15)] if not 0xd800<=i<=0xdfff) for _ in range(256)]
        for start in range(0,len(samples),80):
            src=imports+func+alt
            for value in samples[start:start+80]:
                src += f"s={value!r}\nsend(s)\nsend(s)\nother(s)\nFilter('ignore')\nsend(s)\nFilter('always')\nsend(s)\nsend(s)\nFilter('default')\nsend(s)\nsend(s)\n"
            compare(src+"print('ok')\n")
        compare(imports+func+alt+'''send("same")
send("same")
Filter("default")
send("same")
Filter("default")
send("same")
other("same")
Notify("same"); Notify("same")
Notify(
    "multiline",
    UserWarning)
Filter("ignore")
Notify("gone")
Filter("always")
Notify("same"); Notify("same")
''')
        compare(imports+func+"s="+repr("é"*32768)+"\nsend(s)\nFilter('ignore')\nsend(s)\n")
        compare(imports+func+"for i in range(4096):\n    send(str(i))\nsend('4095')\nFilter('default')\nsend('4095')\n")
        for src,token in (
            (imports+"Notify("+repr("x"*65537)+")\n",b"65536 UTF-8 bytes"),
            (imports+"Filter('ignore')\nNotify("+repr("é"*32769)+")\n",b"65536 UTF-8 bytes"),
            (imports+func+"for i in range(4097):\n    send(str(i))\n",b"4096 distinct message/line entries"),
        ):
            build(src)
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True)
                assert actual.returncode!=0 and token in actual.stderr and b"test.py:" in actual.stderr
                total+=1
        rejects=["Notify()", "Notify(1)", "Notify(None)", "Notify(b'x')", "Notify('x', RuntimeWarning)",
            "Notify('x', UserWarning, 2)", "Notify('x', category=UserWarning)", "Notify(*['x'])",
            "Filter('error')", "Filter('once')", "Filter('module')", "Filter('ignore', UserWarning)",
            "Filter(action='always')", "a='default'; Filter(a)", "x=Notify('x')",
            "print(Filter('default'))", "W.resetwarnings()", "UserWarning='x'; Notify('x', UserWarning)",
            "Notify('x', UserWarning)\nUserWarning='x'", "__warningregistry__=1\nNotify('x')",
            "__builtins__='x'\nNotify('x')", "__name__='x'\nNotify('x')",
            "def f(UserWarning: str)->None:\n    Notify('x', UserWarning)\nf('x')",
            "def f()->None:\n    Notify('x', UserWarning)\n    UserWarning='x'\nf()",
            "from warnings import *", "from warnings import warn as UserWarning",
            "import warnings as print", "from warnings import catch_warnings",
            "open('marker','w')\nNotify('x')"]
        for statement in rejects:
            inp.write_text(imports+statement+"\n",encoding="utf-8")
            output.write_bytes(b"keep")
            for mode in ("stdout","existing","new"):
                new=path/"new.rs"
                argv=[sys.executable,str(ROOT/'py2rust.py'),str(inp)]
                if mode!="stdout": argv+=["-o",str(output if mode=="existing" else new)]
                r=run(argv,path)
                assert r.returncode!=0 and not r.stdout and b"test.py:" in r.stderr,(statement,r.stderr)
                assert output.read_bytes()==b"keep" and not new.exists() and not (path/"marker").exists()
                total+=1
        inp.unlink()
    print(f"PASS warnings: {total} compiled debug/optimized comparisons, runtime bounds and atomic rejections; {cases} reference warning headers")

if __name__=="__main__":
    main()
