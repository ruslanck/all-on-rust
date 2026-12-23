"""Offline CPython 3.12.16 argparse single-positional oracle and native CLI."""
import argparse
import contextlib
import io
import itertools
import os
from pathlib import Path
import random
import shutil
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENV = {"LC_ALL":"C.UTF-8", "COLUMNS":"80", "PYTHONUTF8":"1",
       "PYTHONIOENCODING":"utf-8", "PATH":""}

def rs(value):
    return '"' + ''.join({'\\':'\\\\','"':'\\"','\n':'\\n','\r':'\\r','\t':'\\t'}.get(c,
        c if c.isprintable() else f'\\u{{{ord(c):x}}}') for c in value) + '"'

def oracle(prog, field, args):
    p=argparse.ArgumentParser(prog=prog)
    p.add_argument(field)
    out, err=io.StringIO(),io.StringIO()
    try:
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            n=p.parse_args(args)
        return ("Value", getattr(n,field))
    except SystemExit as error:
        assert error.code in (0,2)
        return ("Exit",error.code,out.getvalue()+err.getvalue())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args()
    if sys.implementation.name!="cpython" or sys.version_info[:3]!=(3,12,16) or not sys.platform.startswith("linux"):
        parser.error("reference requires CPython 3.12.16 on Linux")
    rustc=shutil.which(args.rustc)
    if not rustc:parser.error("rustc not found")
    # Keep reference layout deterministic even when parent has a narrow terminal.
    os.environ["COLUMNS"]="80"
    tokens=["","hello","ж 😀","-","--","--unknown","--help","-h","-hh","-hx","-h-h",
        "-h=", "-hh=x","--h","--he=x","--=q","-1","-.1","-١٢","-９.３","-1\n",
        "-1.","-x z","-x\t","--help=😀","-h\n","-h'\"","--x=7"]
    cases=[[]]+[[x] for x in tokens]+[list(v) for v in itertools.product(tokens[:16],repeat=2)]
    rng=random.Random(652026)
    cases += [[rng.choice(tokens) for _ in range(rng.randrange(9))] for _ in range(950)]
    fixture=[]
    for i, words in enumerate(cases):
        field=['a','message','a'*24][i%3]
        prog=['test','some-tool.py','x'*24][i%3]
        outcome=oracle(prog,field,words)
        rust_outcome=(f'py_argparse::Outcome::Value({rs(outcome[1])}.into())'
                      if outcome[0]=='Value' else
                      f'py_argparse::Outcome::Exit {{code:{outcome[1]},text:{rs(outcome[2])}.into()}}')
        fixture.append(f'assert_eq!(py_argparse::parse({rs(prog)},{rs(field)},&vec!['
            +','.join(rs(x)+'.into()' for x in words)+f']),{rust_outcome});')
    with tempfile.TemporaryDirectory(prefix="aor-argparse-") as tmp:
        cwd=Path(tmp);src=cwd/"test.py";native=cwd/"test.rs"
        src.write_text("import argparse as A\nfrom argparse import ArgumentParser as P\n"
            "p=P(); q=p\nq.add_argument('message')\na=p.parse_args()\n"
            "print(a.message); print(a); print(bool(a),bool(q),a==p.parse_args())\n"
            "r=A.ArgumentParser(prog='custom');r.add_argument('value');print(r.parse_args().value)\n", encoding="utf-8")
        sp.run([sys.executable,"-I",ROOT/"py2rust.py",src,"-o",native],check=True)
        for opt in ([],["-O"]):
            exe=cwd/"cli"
            sp.run([rustc,"--edition=2021",*opt,native,"-o",exe],check=True)
            for words in cases[:55]+cases[-25:]:
                py=sp.run([sys.executable,"-X","utf8",src.name,*words],cwd=cwd,env=ENV,capture_output=True,timeout=10)
                rs_run=sp.run([exe,src.name,*words],cwd=cwd,env=ENV,capture_output=True,timeout=10)
                assert (py.returncode,py.stdout,py.stderr)==(rs_run.returncode,rs_run.stdout,rs_run.stderr),(words,py,rs_run)
        with native.open("a",encoding="utf-8") as file:
            file.write("\n#[test]\nfn exact_vectors(){\n"+"\n".join(fixture)+"\n}\n")
        for opt in ([],["-O"]):
            exe=cwd/"native"
            sp.run([rustc,"--edition=2021","--test",*opt,native,"-o",exe],check=True)
            sp.run([exe,"--exact","exact_vectors"],cwd=cwd,env=ENV,check=True)
    print(f"{len(cases)} exact parser vectors and 80 actual CLI cases each debug/optimized.")
if __name__=="__main__":main()
