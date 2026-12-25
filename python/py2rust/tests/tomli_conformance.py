"""Pinned tomli 2.5.0 reference vs native Rust for the restricted literal grammar."""
from __future__ import annotations
import argparse
import hashlib
import itertools
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import tomllib

PIN = "32a7b79ac57a2e83670ce329ccf675798bc5a2094783a63676866b70503f2e2b"
ROOT = Path(__file__).resolve().parents[1]
HEADER = "import tomli as t\nfrom tomli import loads as parse\n"
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _.,:/@+!?=#%&*(){}<>;-"
INTS = ("0", "-0", "+0", "-1", "+123", "170141183460469231731687303715884105727", "-170141183460469231731687303715884105728")

def generate():
    fixed = []
    # Exhaustively vary the admissible punctuation in quoted values and legal whitespace/comment forms.
    for q, nl, pad, suffix in itertools.product(('"', "'"), ('\n', '\r\n'), ('', ' ', '  '), ('', '# note', ' # punctuation !#;[]')):
        lines = [pad+'# standalone comment []="quote"']
        values = ["true", "false", *INTS, q+q, q+ALPHABET+q, q+"  trailing  "+q, q+"#a=b  "+q]
        lines += [pad+f"root{pad}={pad}{q}root{q}{pad}{suffix}", pad+f"[{pad}Room-1{pad}]{pad}{suffix}"]
        lines += [pad+f"K{i}_{pad}={pad}{v}{pad}{suffix}" for i,v in enumerate(values)]
        lines += [pad+f"[{pad}room-1{pad}]{pad}{suffix}", pad+f"[{pad}123{pad}]{pad}{suffix}", pad+f"root{pad}={pad}+8{pad}{suffix}"]
        fixed.append(nl.join(lines))
    fixed += ["", " ", "# empty", "[A]\n[a]\nkey = true", "_=1\n-=2\nX=3\n[0]\nR=false",
              "A"*64+"=1\n["+"B"*64+"]\n"+"C"*64+"=-0",
              "x=\""+"a"*4092+"\"", "#"+ "x"*4095]
    rng=random.Random(14921)
    for i in range(560):
        nl=rng.choice(("","\n","\r\n"))
        # actual rows always separated by a newline, optional final delimiter.
        sep=rng.choice(("\n","\r\n"))
        rows=[]
        for group in range(rng.randrange(1,5)):
            pad=' '*rng.randrange(4)
            if group:
                rows.append(pad+"["+(" "*rng.randrange(3))+f"G-{group}_"+(" "*rng.randrange(3))+"] # group")
            for k in range(rng.randrange(0,8)):
                pad=' '*rng.randrange(4); q=rng.choice(('"',"'"))
                token=rng.choice(["true","false",str(rng.randrange(-(1<<127),1<<127)),q+''.join(rng.choices(ALPHABET,k=rng.randrange(0,45)))+q])
                rows.append(f"{pad}v{k}-{i}{pad}={pad}{token}"+rng.choice((""," ","# note")))
        fixed.append(sep.join(rows)+nl)
    return fixed

def scenario(docs):
    text=[HEADER]
    invocations=[]
    for i,doc in enumerate(docs):
        invocations.append(f"scenario_{i}()")
        text += [f"def scenario_{i}() -> None:", f"    x={'t.loads' if i%2 else 'parse'}({doc!r})", "    alias = x", "    print(len(x), bool(x))"]
        res=tomllib.loads(doc)
        for key,val in res.items():
            access=f"alias[{key!r}]"
            if isinstance(val,dict):
                text += [f"    print(len({access}), bool({access}))"]
                for k in val:text += [f"    print({access}[{k!r}])"]
            else:text += [f"    print({access})"]
        # Rebinding same exact shape (alias remains a prior immutable snapshot).
        text += [f"    x = parse({doc!r})", "    print(len(alias), len(x))"]
    text += invocations
    return '\n'.join(text)+'\n'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN, "wrong reference wheel"
    converter=args.converter.resolve()
    rustc=shutil.which(args.rustc);assert rustc
    refenv={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    refenv.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",PYTHONPATH=str(wheel))
    env={k:v for k,v in refenv.items() if k!='PYTHONPATH'}
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=generate()
    total=0;runs=0;rejects=0
    with tempfile.TemporaryDirectory(prefix='aor-tomli-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        probe=run([sys.executable,'-S','-c',"import tomli,sys; print(tomli.__version__); assert sys.argv[1] in tomli.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'2.5.0\n'
        # Compare reference structural/value types with stdlib for every admissible synthetic document before execution.
        src.write_text("import tomli,tomllib\ndef check(d):\n a,b=tomli.loads(d),tomllib.loads(d)\n assert a==b,(d,a,b)\n for k in a:\n  assert type(a[k])==type(b[k])\n  if isinstance(a[k],dict):\n   for v in a[k]: assert type(a[k][v])==type(b[k][v])\n"+''.join(f"check({d!r})\n" for d in docs))
        p=run([sys.executable,'-S',src],folder,refenv);require(p)
        for i in range(0,len(docs),24):
            src.write_text(scenario(docs[i:i+24]))
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_toml' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout)
        outside = (
            'a=1\na=2', '[A]\n[A]', 'a=1\n[a]', '[a]\nb=1\nb=2', '[a]\n[b]\n[a]',
            'a=01','a=1_000','a=1.5','a=1e2','a=0x40','a=2024-01-02','a=nan','a=True',
            'a=[1]','a={b=1}','a.b=1','[a.b]','[[a]]','"a"=1','a=','[]','a=1 x=1',
            'a="\\n"',"a='\\u0041'",'a="é"','a="a\tb"','a=1\r# bad','a=\t1','#\x00',
            'x=170141183460469231731687303715884105728','x=-170141183460469231731687303715884105729',
            'a'*65+'=1','['+'a'*65+']','#'+'x'*4096,'a="missing','a="""no"""',
            "a='''no'''",'a="bracket ["','\ufeffa=1','# é',
        )
        operations=[f"parse({x!r})" for x in outside]+[
            "parse()", "parse('a=1',1)", "parse(s='a=1')","parse('a=1', parse_float=float)",
            "parse(*['a=1'])", "parse(b'a=1')","parse('a='+'1')","x='a=1'\nparse(x)",
            "print(parse('a=1'))","print(parse('a=1')['missing'])","print(parse('a=1')[0])",
            "x=parse('a=1')\nx['a']=2","x=parse('a=1')\nprint(x.get('a'))",
            "x=parse('[a]')\nfor k in x: print(k)","x=parse('a=1')\nx=parse('b=1')",
            "t.load('DO_NOT_OPEN')","t.dumps('a')","t.TOMLDecodeError()","from tomli import *",
            "from tomli import load","import tomli as print","from tomli import loads as __builtins__",
            "t=1","parse=2",'parse(open("MUST_NOT_EXIST","w"))',
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED',(stmt, arg, rejected.stdout, rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in ('import tomli\n','import tomli as T\n','from tomli import loads\n','from tomli import loads as L\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_toml' not in b.stdout
    print(f'PASS tomli: {len(docs)} reference documents, {runs} actual binaries, {total} exact stdout bytes, {rejects} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
