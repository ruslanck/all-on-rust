#!/usr/bin/env python3
"""Native ValueError formatting against isolated CPython 3.12.16."""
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
    rng=random.Random(73)
    imports="import traceback as T\nfrom traceback import format_exception_only as F\n"
    samples=["", " ", "\n\r\t\x00", "'\"\\", "'", '"', "ёж 中文 🐈", "e\u0301", "\u200b\u2028\ufdd0", "\U0010ffff", "x"*8192]
    samples += [chr(i) for i in range(256)]
    samples += [chr(i) for i in range(0x10ffff,0,-4093) if not 0xd800<=i<=0xdfff]
    for _ in range(512):
        nums=[rng.randrange(0x110000) for _ in range(rng.randrange(1,18))]
        samples.append(''.join(chr(i) for i in nums if not 0xd800<=i<=0xdfff))
    errors=[1,-2,2,-3,-(1<<63),(1<<63)-1,-(1<<63)-1,1<<63,-(1<<127),(1<<127)-1]
    rejects=["F()","F(ValueError,ValueError(),ValueError())","F(value=ValueError())",
             "F(ValueError('x', 'y'))","F(ValueError(0))","F(ValueError(True))",
             "F(ValueError(None))","F(ValueError(b'x'))","F(ValueError(*['x']))",
             "F(ValueError(message='x'))","F(TypeError('x'))","F(TypeError,ValueError())",
             "F(None,ValueError())","F(ValueError)","F('x')","e=ValueError('x')",
             "raise ValueError('x')","print(F(ValueError())[:])",
             "print(F(ValueError())[True])","F(ValueError()).append('x')",
             "F(ValueError())[0]='x'","print(F(ValueError())<F(ValueError()))",
             "T.format_exc()","print(T.TracebackException)","from traceback import *",
             "import traceback as print","from traceback import format_exception_only as ValueError",
             "ValueError='x'\nF(ValueError())","F(ValueError())\nValueError='x'",
             "def lookup(ValueError: str)->str:\n    return F(ValueError())[0]\nprint(lookup('x'))"]
    total=0
    code=imports+"def lookup(s: str)->str:\n    return F(ValueError(s))[0]\n"
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        for start in range(0,len(samples),80):
            src=code+''.join(f"s={v!r}\na=F(ValueError(s))\nb=T.format_exception_only(ValueError,ValueError(s))\nprint(a,str(a),len(a),bool(a),a==b,a!=b,lookup(s),b[-1])\n" for v in samples[start:start+80])
            src+="print(F(ValueError()),F(ValueError,ValueError()),F(ValueError('')))\nfor line in a:\n    print(line)\nfor line in F(ValueError()):\n    print(line)\n"
            inp.write_text(src,encoding="utf-8")
            ref=run([sys.executable,"-I","-X","utf8",inp],path); checked(ref)
            checked(run([sys.executable,ROOT/"py2rust.py",inp,"-o",output],path))
            for mode in [[],["-O"]]:
                checked(run([RUSTC,"--edition=2021",*mode,output,"-o",binary],path))
                actual=run([binary],path,native=True)
                assert (actual.returncode,actual.stdout,actual.stderr)==(ref.returncode,ref.stdout,ref.stderr)
            total+=len(ref.stdout)
        for i in errors:
            inp.write_text(imports+f"print(F(ValueError())[ {i} ])\n",encoding="utf-8")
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
    print(f"{len(samples)} messages; {total} stdout bytes each debug/-O; {len(errors)} bounds each; {len(rejects)} rejected forms in 3 atomic modes")

if __name__=="__main__":
    main()
