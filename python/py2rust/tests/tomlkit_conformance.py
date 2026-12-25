"""Pinned tomlkit 0.15.3 reference vs native Rust for unchanged bounded TOML."""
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

PIN = "a83ce6de3b648e68dd9b50aabadad749ba823eb58b1d026f3c0a283c4767a9c1"
ROOT = Path(__file__).resolve().parents[1]
HEADER = "import tomlkit as t\nfrom tomlkit import parse as p, dumps as d\n"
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
    fixed += ["", "a=1\n[A]\r\n# mixed\nflag=true\r\n", "#"+''.join(chr(c) for c in range(32,127)), " ", "# empty", "[A]\n[a]\nkey = true", "_=1\n-=2\nX=3\n[0]\nR=false",
              "A"*64+"=1\n["+"B"*64+"]\n"+"C"*64+"=-0",
              "x=\""+"a"*4092+"\"", "#"+ "x"*4095]
    rng=random.Random(13714)
    for i in range(500):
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
    code=[HEADER]
    templates=("t.dumps(t.parse({!r}))","d(p({!r}))","d(t.parse({!r}))","t.dumps(p({!r}))")
    for i,doc in enumerate(docs):
        code.append("print("+templates[i%4].format(doc)+")")
    return "\n".join(code)+"\n"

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
    with tempfile.TemporaryDirectory(prefix='aor-toml-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'

        probe=run([sys.executable,'-S','-c',"import tomlkit,sys; print(tomlkit.__version__); assert sys.argv[1] in tomlkit.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'0.15.3\n'
        src.write_text("import tomlkit\ndef check(d):\n assert tomlkit.dumps(tomlkit.parse(d))==d,repr(d)\n"+''.join(f"check({d!r})\n" for d in docs))
        require(run([sys.executable,'-S',src],folder,refenv))
        for i in range(0,len(docs),24):
            src.write_text(scenario(docs[i:i+24]))
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            assert want.stdout==('\n'.join(docs[i:i+24])+'\n').encode()
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_tomlkit' in rust.read_bytes() and b'mod py_toml {' in rust.read_bytes()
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

        operations=[f"d(p({x!r}))" for x in outside]+[
            "p()", "p('a=1')", "d(p('a=1'),1)", "d(p(s='a=1'))", "d(p('a=1',1))",
            "d(*[p('a=1')])","d(p(*['a=1']))","d(p(b'a=1'))","d(p('a='+'1'))",
            "x='a=1'\nd(p(x))","d('a=1')","d(p('a=1').get('a'))","x=p('a=1')","d({'a':1})",
            "t.load('MUST_NOT_EXIST')","t.dump('a')","t.document()","from tomlkit import *",
            "from tomlkit import load","import tomlkit as print","from tomlkit import parse as __builtins__",
            "t=1","p=2","d=2",'d(p(open("MUST_NOT_EXIST","w")))',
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
        for header in ('import tomlkit\n','import tomlkit as T\n','from tomlkit import parse\n','from tomlkit import dumps as D\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_tomlkit' not in b.stdout
    print(f'PASS tomlkit: {len(docs)} reference documents, {runs} actual binaries, {total} exact stdout bytes, {rejects} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
