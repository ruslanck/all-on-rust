#!/usr/bin/env python3
"""Compare the native immutable metadata table against CPython 3.12.16."""
import dis
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RUSTC=os.environ.get("RUSTC","rustc")

def run(args,cwd,native=False):
    return sp.run(args,cwd=cwd,capture_output=True,timeout=120,
                  env=os.environ | ({"PATH":""} if native else {}))

def checked(r):
    assert r.returncode==0,(r.args,r.stderr.decode(errors="replace"))

def main():
    assert sys.version_info[:3]==(3,12,16)
    assert len(dis.opname)==267 and sum(x.startswith("<") for x in dis.opname)==127
    imports="import dis as D\nfrom dis import opname as Names\n"
    rng=random.Random(72)
    samples=list(range(-267,267))+[rng.randrange(-267,267) for _ in range(512)]
    errors=[-268,267,-269,268,-9999,9999,-(1<<63),(1<<63)-1,
            -(1<<63)-1,1<<63,-(1<<127),(1<<127)-1]
    rejects=["print(Names)","print(D.opname)","alias=Names","print(Names[:])",
             "print(Names[1:2:1])","print(Names[True])","print(Names[False])",
             "print(Names[1.0])","print(Names[1j])","print(Names['0'])",
             "print(Names[b'0'])","print(Names[None])","print(Names[[0]])",
             "print(Names[0,1])","print(Names[(0,1)])","Names[0]='x'",
             "D.opname=[]","Names=[]","Names.append('x')","D.other(0)",
             "print(D.opmap)","from dis import opmap","from dis import *",
             "import dis as print","from dis import opname as __annotations__",
             "print(D.opname[170141183460469231731687303715884105728])",
             "print(D.opname())", "D.opname.append('x')", "del Names[0]"]
    total=0
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        code=imports+"def lookup(i: int) -> str:\n    return D.opname[i]\n"
        for start in range(0,len(samples),80):
            src=code+''.join(f"i = {v}\nprint(i, lookup(i), Names[i])\n" for v in samples[start:start+80])
            inp.write_text(src,encoding="utf-8")
            ref=run([sys.executable,"-I","-X","utf8",inp],path); checked(ref)
            checked(run([sys.executable,ROOT/"py2rust.py",inp,"-o",output],path))
            for mode in [[],["-O"]]:
                checked(run([RUSTC,"--edition=2021",*mode,output,"-o",binary],path))
                actual=run([binary],path,native=True)
                assert (actual.returncode,actual.stdout,actual.stderr)==(ref.returncode,ref.stdout,ref.stderr)
            total+=len(ref.stdout)
        for i in errors:
            inp.write_text(code+f"print(lookup({i}))\n",encoding="utf-8")
            ref=run([sys.executable,"-I","-X","utf8",inp],path)
            assert ref.returncode and not ref.stdout and b"IndexError:" in ref.stderr
            message=ref.stderr.strip().splitlines()[-1]
            checked(run([sys.executable,ROOT/"py2rust.py",inp,"-o",output],path))
            for mode in [[],["-O"]]:
                checked(run([RUSTC,"--edition=2021",*mode,output,"-o",binary],path))
                actual=run([binary],path,native=True)
                assert actual.returncode and not actual.stdout and message in actual.stderr,(i,actual.stderr,message)
        for statement in rejects:
            inp.write_text(imports+statement+"\n",encoding="utf-8")
            sentinel=path/"sentinel.rs"; sentinel.write_bytes(b"keep")
            new=path/"new.rs"
            for args in ([],["-o",new],["-o",sentinel]):
                out=run([sys.executable,ROOT/"py2rust.py",inp,*args],path)
                assert out.returncode and b"error:" in out.stderr and not out.stdout, (statement,out.stderr)
                assert sentinel.read_bytes()==b"keep" and not new.exists()
    print(f"{len(samples)} indices; {total} stdout bytes each debug/-O; {len(errors)} bounds each; {len(rejects)} rejected forms in 3 atomic modes")

if __name__=="__main__":
    main()
