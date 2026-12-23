#!/usr/bin/env python3
"""Compare bounded literal expression trees and native traversal with CPython 3.12.16."""
import ast
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")

def run(args, cwd, native=False):
    return sp.run(args, cwd=cwd, capture_output=True, timeout=120,
                  env=os.environ | ({"PATH": ""} if native else {}))

def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace"))

def balanced(n):
    if n == 1:
        return "1"
    return "(" + balanced(n//2) + "+" + balanced(n-n//2) + ")"

def main():
    assert sys.version_info[:3] == (3,12,16), sys.version
    rng = random.Random(69)
    atoms = ["x", "_", "__debug__", "foo_123", "0", "0xDeAd", "0b1_010", "0o7", "12_345",
             str((1<<127)-1), "0x7" + "f"*31, "1"]
    ops = ("+", "-", "*", "/", "//", "%", "**")
    def expr(depth):
        if depth <= 0 or rng.randrange(4) == 0:
            return rng.choice(atoms)
        if rng.randrange(4) == 0:
            return rng.choice(("+", "-")) + "(" + expr(depth-1) + ")"
        return "(" + expr(depth-1) + " " + rng.choice(ops) + " " + expr(depth-1) + ")"
    expressions = atoms + ["x + 1", "1/0", "x**-2", "-(+x)", "((0))", "1 + \\\n  0",
                           "(\n\tx #first\n  +\r\n  2\r\n)", "x\r# trailing comment", "x #"+ "a"*4093,
                           "a"*4096, "-"*30+"1", "+"+balanced(85), "((x + 2) * 3) ** 4 // 5 % 6 - 7"]
    expressions += [expr(rng.randrange(1,5)) for _ in range(120)]
    assert len(list(ast.walk(ast.parse("+"+balanced(85), mode="eval")))) == 256
    lines = ["import ast as A", "from ast import parse as P, dump as D, walk as W"]
    for i, expression in enumerate(expressions):
        literal = repr(expression)
        lines += [f"tree={'P' if i%2 else 'A.parse'}({literal},mode='eval')",
                  "alias=tree", "print(D(alias), A.dump(tree,include_attributes=True))",
                  "for n in W(alias):", "    print(D(n,include_attributes=True))",
                  "print(D(n), bool(n))"]
    lines += ["tree=P('x + 1',mode='eval')",
              "for n in W(tree):", "    if D(n) == 'Add()':", "        break", "print(D(n))",
              "for n in W(tree):", "    if D(n) == 'Add()':", "        continue", "    print(D(n))"]
    code = "\n".join(lines)+"\n"
    too_many = "+" + balanced(85).replace("1","x",1)
    assert len(list(ast.walk(ast.parse(too_many,mode="eval")))) == 257
    rejects = ["P('x')", "P('x',mode='exec')", "P('x','eval')", "P(source='x',mode='eval')",
               "P('x',mode='eval', filename='a')", "P('x(',mode='eval')", "P('x()',mode='eval')",
               "P('x.attr',mode='eval')", "P('True',mode='eval')", "P('1.5',mode='eval')",
               "P('x & y',mode='eval')", "P('x #я',mode='eval')", "P('x\\x00',mode='eval')",
               "D(tree, include_attributes=1)", "D(tree, annotate_fields=False)", "D(tree,indent=2)",
               "D(tree, False)", "W(tree)", "tree.body", "print(tree)", "print(tree==tree)",
               "tree.body=1", "P('x',mode=m)", "P(x,mode='eval')",
               f"P({('a'*4097)!r},mode='eval')", f"P({('-'*31+'1')!r},mode='eval')",
               f"P({too_many!r},mode='eval')", f"P({str(1<<127)!r},mode='eval')"]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        inp.write_text(code, encoding="utf-8")
        ref=run([sys.executable,"-I","-X","utf8",inp],path); checked(ref)
        checked(run([sys.executable,ROOT/"py2rust.py",inp,"-o",output],path))
        for mode in [[], ["-O"]]:
            checked(run([RUSTC,"--edition=2021",*mode,output,"-o",binary],path))
            actual=run([binary],path,native=True)
            assert (actual.returncode,actual.stdout,actual.stderr)==(ref.returncode,ref.stdout,ref.stderr)
        for statement in rejects:
            inp.write_text("from ast import parse as P,dump as D,walk as W\ntree=P('x + 1',mode='eval')\nx='x'\nm='eval'\n"+statement+"\n")
            sentinel=path/"sentinel.rs"; sentinel.write_bytes(b"keep")
            new=path/"new.rs"
            for args in ([],["-o",new],["-o",sentinel]):
                r=run([sys.executable,ROOT/"py2rust.py",inp,*args],path)
                assert r.returncode and b"error:" in r.stderr and not r.stdout, (statement,r.stderr)
                assert sentinel.read_bytes()==b"keep" and not new.exists()
    print(f"{len(expressions)} expressions, {len(ref.stdout)} exact stdout bytes, actual generated Rust debug/-O; {len(rejects)} rejected forms in 3 atomic modes")

if __name__=="__main__":
    main()
