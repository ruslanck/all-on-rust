"""Compare the bounded JSON-list encoder with pinned jsonpickle 4.1.4."""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path
import random
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

PIN="c46024ba4acd8adb9a8b8485d074e141cbfacafe334c2aa982e5b32efabc2f0e"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import jsonpickle\nimport jsonpickle as jp\nfrom jsonpickle import encode as e\nimport heapq as h\n"
MIN,MAX=-(1<<127),(1<<127)-1

def documents():
    docs=[[],[0],[MIN,MAX],[-1,0,1],[1]*4096,[0]*4095]
    for bits in range(1,127):
        n=1<<bits
        docs.append([n-1,n,n+1,-n-1,-n,-n+1])
    for n in (1,9,10,31,32,63,64,127,128,255,256,1023,1024,2048):
        docs.append([MIN,MAX,0,1,-1]* (n//5)+[0]*(n%5))
    rng=random.Random(938)
    for i in range(360):
        docs.append([rng.randrange(MIN,MAX+1) for _ in range(rng.randrange(0,160))])
    return docs

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN,"wrong reference wheel"
    converter=args.converter.resolve()
    rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=documents();total=runs=rejects=caps=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-jsonpickle-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        # Copy package Python modules and version metadata from pinned wheel;
        # never extract arbitrary paths or install optional dependencies.
        with zipfile.ZipFile(wheel) as z:
            for info in z.infolist():
                name=info.filename
                if not (name.startswith("jsonpickle/") and name.endswith(".py")
                        or name=="jsonpickle-4.1.4.dist-info/METADATA"):
                    continue
                path=Path(name)
                assert not path.is_absolute() and ".." not in path.parts
                assert not stat.S_ISLNK(info.external_attr>>16) and info.file_size < 1024*1024
                target=ref/path;target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(z.read(info))
        refenv=env|{"PYTHONPATH":str(ref)}
        r=run([sys.executable,'-S','-c','import jsonpickle; print(jsonpickle.__version__)'],folder,refenv)
        require(r);assert r.stdout==b'4.1.4\n',r.stdout
        def actual(text):
            nonlocal total,runs
            src.write_text(text,encoding='utf-8')
            refresult=run([sys.executable,'-S','-W','ignore::DeprecationWarning',src],folder,refenv)
            require(refresult);assert not refresult.stderr,refresult.stderr
            conv=run([sys.executable,converter,src,'-o',rust],folder);require(conv)
            data=rust.read_bytes()
            assert b'mod py_jsonpickle' in data and b'mod py_json' in data
            for opt in ('0','3'):
                build=run([rustc,'--edition=2021','-Awarnings','-C','opt-level='+opt,rust,'-o',exe],folder);require(build)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==refresult.stdout and not got.stderr,(got.stdout[:200],refresult.stdout[:200],got.stderr)
                total+=len(got.stdout);runs+=1;sha.update(got.stdout)
        # Separate large arrays so source/build size stays bounded.
        batch=[]
        for i,v in enumerate(docs):
            literal=repr(v)
            batch.append(f'print(e({literal},unpicklable=False))')
            if len(batch)>=24 or len(v)>1000 or i==len(docs)-1:
                actual(HEADER+'\n'.join(batch)+'\n');batch=[]
        actual(HEADER+"""def once(n:int)->int:
    print("first")
    return n
a=[2,4,8]
b=a
x=e(a,unpicklable=False)
h.heappush(b,-9)
print(x,e(a,unpicklable=False))
print(e([once(h.heappop(a)),h.heappop(b)],unpicklable=False))
print(jp.encode(b,unpicklable=False),jsonpickle.encode(b,unpicklable=False))
print(len(x),bool(x),x+"!")
""")
        malformed=[
            'e()','e([])','e([],False)','e([],unpicklable=True)','e([],unpicklable=0)',
            'e([],unpicklable=not True)','e([],unpicklable=False,keys=False)','e([],unpicklable=False,unpicklable=False)',
            'e([],unpicklable=False,backend=None)','e(obj=[],unpicklable=False)','e(*[[]],unpicklable=False)',
            'e([],**{"unpicklable":False})','e(1,unpicklable=False)','e("x",unpicklable=False)',
            'e(None,unpicklable=False)','e(True,unpicklable=False)','e((1,),unpicklable=False)',
            'e([True],unpicklable=False)','e([1.5],unpicklable=False)','e([[1]],unpicklable=False)',
            'e([1,"x"],unpicklable=False)','e({"x":1},unpicklable=False)',
            'e([170141183460469231731687303715884105728],unpicklable=False)',
            'e('+repr([1]*4097)+',unpicklable=False)','jp.decode("[]")','jp.dumps([],unpicklable=False)',
            'jp.set_preferred_backend("json")','e(open("NEVER_FILE","w"),unpicklable=False)',
            'import jsonpickle as print','from jsonpickle import decode','from jsonpickle import *',
            'from jsonpickle import encode as __annotations__','e=2','jp=2','flag=False\ne([],unpicklable=flag)',
        ]
        for statement in malformed:
            src.write_text(HEADER+statement+'\n',encoding='utf-8')
            for mode in ('stdout','new','existing'):
                rust.unlink(missing_ok=True)
                if mode=='existing':rust.write_bytes(b'preserve\n')
                got=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])],folder)
                assert got.returncode!=0 and not got.stdout and b'error:' in got.stderr and b'Traceback' not in got.stderr,(statement,got.stdout,got.stderr)
                if mode=='existing':assert rust.read_bytes()==b'preserve\n'
                else: assert not rust.exists()
                assert not (folder/'NEVER_FILE').exists()
                rejects+=1
        src.write_text(HEADER+'a='+repr([0]*4097)+'\nprint(e(a,unpicklable=False))\n',encoding='utf-8')
        require(run([sys.executable,converter,src,'-o',rust],folder))
        for opt in ('0','3'):
            require(run([rustc,'--edition=2021','-Awarnings','-C','opt-level='+opt,rust,'-o',exe],folder))
            got=run([exe],folder,env|{"PATH":""})
            assert got.returncode!=0 and not got.stdout and b'jsonpickle list exceeds 4096 elements' in got.stderr,got.stderr
            caps+=1
        src.write_text('print(1)\n')
        bare=run([sys.executable,converter,src],folder);require(bare)
        src.write_text(HEADER+'print(1)\n')
        inert=run([sys.executable,converter,src],folder);require(inert)
        assert bare.stdout==inert.stdout and b'mod py_jsonpickle' not in inert.stdout
    print(f"PASS jsonpickle: {len(docs)} reference lists, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, {caps} dynamic caps, 1 inert import check")

if __name__=='__main__':main()
