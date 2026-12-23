#!/usr/bin/env python3
"""Check bounded literal tokenize adapter against CPython 3.12.16 on synthetic inputs."""
import io
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile
import tokenize

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")

def run(args, cwd, native=False):
    return sp.run(args, cwd=cwd, capture_output=True, timeout=120,
                  env=os.environ | ({"PATH": ""} if native else {}))

def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace"))

def main():
    assert sys.version_info[:3] == (3,12,16), sys.version
    r = random.Random(70)
    samples = ["a=1", "_=0", "if=00", "x=01_2", "x = 0xff\t \r\n",
               "Y\t=\t0X_0_F\n", "x=0b_10", "x=0o_12", "x=0B1_01",
               "x=0O7", "x=1 ", "x=1\t", "x=2\r\n",
               "x="+"1"*4094, "a"*4094+"=1", "x=1"+" "*4091,
               "x="+"9"*4092+"\r\n"]
    for _ in range(240):
        prefix, digits = r.choice([("", "0123456789"), ("0b","01"), ("0B","01"),
                                  ("0X","0123456789aAbBcCdDeEfF"),("0x","0123456789aAbBcCdDeEfF"),
                                  ("0o","01234567"),("0O","01234567")])
        n = r.randrange(1,65)
        value = prefix + ("_" if prefix and r.randrange(3)==0 else "")
        value += "".join(r.choice(digits) + ("_" if i+1 < n and r.randrange(3)==0 else "")
                         for i in range(n))
        name = r.choice(["x", "_", "__debug__", "alpha_1", "class", "ABC123"])
        whitespace = lambda: r.choice(["", " ", "\t", " \t ", "\t\t"])
        samples.append(name+whitespace()+"="+whitespace()+value+whitespace()+r.choice(["","\n","\r\n"]))
    for s in samples:
        assert len(list(tokenize.generate_tokens(io.StringIO(s).readline)))==5, repr(s)
    imports = ("import tokenize as T\nimport io as I\n"
               "from tokenize import generate_tokens as G,tok_name as N\nfrom io import StringIO as S\n")
    rejects = [
        "G(S('x=1').readline)", "S('x=1')", "print(N)", "for t in G(S('x=1').readline()): pass",
        "for t in G(S('x=1').readline, 1): pass", "for t in G(S(initial_value='x=1').readline): pass",
        "source='x=1'\nfor t in G(S(source).readline): pass",
        "for t in G(S('x=1').readline): t.string='x'",
        "for t in G(S('x=1').readline): print(t[0])",
        "for t in G(S('x=1').readline): print(t.start[2])",
        "for t in G(S('x=1').readline): print(t.start[:])",
        "for t in G(S('x=1').readline): print(N[t.string])",
        "for t in G(S('x=1').readline): print(N[1])",
        "for t in G(S('x=1').readline): print(t==t)",
        "for t in G(S('x=1').readline): print(t.start==t.end)",
        "for t in G(S('x=1').readline): print(t.unknown)",
        "for t in G(S('x=1').readline): print(N[t.type+1])",
        "for t in G(S('x=1').readline): print(t.start[True])",
        "for t in G(S('x=1').readline): print(t.start[-3])",
    ]
    for s in ["", " x=1", "\tx=1", "x=1\r", "x=1\nx=2", "x=2#", "x=-2",
              "x=+2","x=1.5","x=2e3","x=0x","x=0b2","x=0o8","x=0x_",
              "x=1__2","x=2_","x=_1","x=1\v","x=1\0","я=1",
              "x=1;","1=2","x==2", "x=0x__F", "x="+"1"*4095]:
        rejects.append(f"for t in G(S({s!r}).readline): print(t)")
    total_bytes=0
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        # Compile and compare batches to avoid a giant optimized Rust unit.
        for start in range(0,len(samples),24):
            code=imports
            for i,s in enumerate(samples[start:start+24]):
                reader = "G(S("+repr(s)+").readline)" if i%2 else "T.generate_tokens(I.StringIO("+repr(s)+").readline)"
                code += (f"for t in {reader}:\n"
                    "    alias=t\n"
                    "    print(t, str(alias))\n"
                    "    print(t.type,t.exact_type,N[t.type],T.tok_name[alias.exact_type])\n"
                    "    print(t.string,t.line,t.start,t.end,t.start[0],t.start[-1],t.end[-2],t.end[1])\n"
                    "print(t,bool(t),bool(t.start))\n")
            code += ("for t in G(S('x=1').readline):\n"
                     "    if N[t.type]=='OP':\n        continue\n"
                     "    print(t)\n"
                     "    if N[t.type]=='NEWLINE':\n        break\n"
                     "print(t)\n")
            inp.write_text(code, encoding="utf-8")
            ref=run([sys.executable,"-I","-X","utf8",inp],path); checked(ref)
            checked(run([sys.executable,ROOT/"py2rust.py",inp,"-o",output],path))
            for mode in [[], ["-O"]]:
                checked(run([RUSTC,"--edition=2021",*mode,output,"-o",binary],path))
                actual=run([binary],path,native=True)
                assert (actual.returncode,actual.stdout,actual.stderr)==(ref.returncode,ref.stdout,ref.stderr)
            total_bytes += len(ref.stdout)
        for statement in rejects:
            inp.write_text(imports+statement+"\n",encoding="utf-8")
            sentinel=path/"sentinel.rs"; sentinel.write_bytes(b"keep")
            new=path/"new.rs"
            for args in ([],["-o",new],["-o",sentinel]):
                out=run([sys.executable,ROOT/"py2rust.py",inp,*args],path)
                assert out.returncode and b"error:" in out.stderr and not out.stdout, (statement,out.stderr)
                assert sentinel.read_bytes()==b"keep" and not new.exists()
    print(f"{len(samples)} assignment sources, {total_bytes} exact stdout bytes each debug/-O, {len(rejects)} rejected forms in 3 atomic modes")
if __name__=="__main__":
    main()
