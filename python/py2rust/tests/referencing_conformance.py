"""Pinned referencing 0.37.0 local literal registry subset vs compiled Rust."""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
import random
import shutil
import stat
import subprocess
import sys
import os
import tempfile
import zipfile

PINS={
"referencing-0.37.0-py3-none-any.whl":"381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231",
"attrs-26.1.0-py3-none-any.whl":"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309",
"rpds_py-2026.9.1-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl":"addeda51556dac7c1a2f14cda62db8b621cd12afba3091d03a96c72932387eab",
"typing_extensions-4.16.0-py3-none-any.whl":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",
}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import referencing as r\nfrom referencing import Registry as G, Resource as R\n"
DIALECT="https://json-schema.org/draft/2020-12/schema"
MIN,MAX=-(1<<127),(1<<127)-1

def chain(regs, query):
    out="G()"
    for uri,doc,opaque in regs:
        out+=f".with_resource({uri!r},R.{'opaque' if opaque else 'from_contents'}({doc!r}))"
    return out+f".contents({query!r})"

def documents():
    rng=random.Random(437623)
    output=[]
    fixed=[
        ({},True),({"":None,"Я":"🦀","c":True,"d":False,"n":MIN,"m":MAX},True),
        ({"$schema":DIALECT+"##","type":"integer","y":"é😀"},False),
        ({"k"*256:"x"*3840},True),({str(i):i for i in range(64)},True),
        ({"$schema":"opaque-dialect","$ref":"urn:remote","a":"$ref remains text"},True),
    ]
    for i,(doc,opaque) in enumerate(fixed):
        r=[("urn:local:a###",doc,opaque)]
        output.append((r,"urn:local:a",doc))
    for i in range(200):
        regs=[]
        effective={}
        count=rng.randrange(1,17)
        for j in range(count):
            uri=f"urn:local:{rng.randrange(0,8)}" + "#"*rng.randrange(0,7)
            opaque=bool(rng.getrandbits(1))
            doc={} if opaque else {"$schema":DIALECT+"#"*rng.randrange(0,4)}
            for k in range(rng.randrange(0,8)):
                name=f"key-{k}-"+rng.choice(("","Я","🦀","日本","\x00","é","'","\\"))
                value=rng.choice((None,True,False,rng.randrange(MIN,MAX+1),f"str-{i}-{j}-{k}Я🦀\x00\n"))
                doc[name]=value
            regs.append((uri,doc,opaque))
            effective[uri.rstrip("#")]=doc
        selected=rng.choice(list(effective));output.append((regs,selected+"#"*rng.randrange(0,8),effective[selected]))
    return output

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference-dir',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    refdir=args.reference_dir.resolve()
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1600:])
    docs=documents();total=runs=rejects=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-referencing-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        for filename,pin in PINS.items():
            wheel=refdir/filename
            assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin,filename
            # Pinned packages only; safe relative paths, no installation.
            with zipfile.ZipFile(wheel) as z:
                for info in z.infolist():
                    name=Path(info.filename)
                    if info.is_dir():continue
                    assert not name.is_absolute() and ".." not in name.parts and not stat.S_ISLNK(info.external_attr>>16)
                    assert info.file_size < 20*1024*1024
                    target=ref/name;target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(z.read(info))
        refenv=env|{"PYTHONPATH":str(ref)}
        version=run([sys.executable,'-S','-c',"from importlib.metadata import version;print(*(version(x) for x in ['referencing','attrs','rpds-py','typing_extensions']))"],folder,refenv)
        require(version);assert version.stdout==b'0.37.0 26.1.0 2026.9.1 4.16.0\n',version.stdout
        def actual(text):
            nonlocal total,runs
            src.write_text(text,encoding='utf-8')
            refresult=run([sys.executable,'-S',src],folder,refenv)
            require(refresult);assert not refresult.stderr,refresult.stderr
            conv=run([sys.executable,converter,src,'-o',rust],folder);require(conv)
            data=rust.read_bytes();assert b'mod py_referencing' in data
            for opt in ('0','3'):
                build=run([rustc,'--edition=2021','-Awarnings','-C','opt-level='+opt,rust,'-o',exe],folder);require(build)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==refresult.stdout and not got.stderr,(got.stdout[:200],refresult.stdout[:200],got.stderr)
                total+=len(got.stdout);runs+=1;sha.update(got.stdout)
        batch=[]
        for i,(regs,uri,doc) in enumerate(docs):
            expr=chain(regs,uri)
            batch.extend([f'print(len({expr}),bool({expr}))'])
            batch.extend(f'print({expr}[{k!r}])' for k in doc)
            if (i%10==9 or i==len(docs)-1 or len(expr)>4096 or len(doc)>24):
                actual(HEADER+'\n'.join(batch)+'\n');batch=[]
        simple=chain([("urn:x",{"a":1},True)],"urn:x")
        malformed=[
            'G()','R.opaque({})',simple,simple+'["missing"]',simple+'[1]',
            'G().contents("urn:x")["a"]', 'G().with_resource("urn:x",R.opaque({})).contents("urn:y")["a"]',
            'G().with_resource("https://x",R.opaque({"a":1})).contents("https://x")["a"]',
            'G().with_resource("urn:x#fragment",R.opaque({"a":1})).contents("urn:x#fragment")["a"]',
            'G().with_resource("urn:Я",R.opaque({"a":1})).contents("urn:Я")["a"]',
            'G().with_resource('+repr('urn:'+'a'*253)+',R.opaque({"a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":1,"a":2})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":[1]})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":{"b":1}})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":b"x"})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":1.5})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":170141183460469231731687303715884105728})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.from_contents({"a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.from_contents({"$schema":"http://json-schema.org/draft-07/schema#","a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({**{"a":1}})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":open("NEVER_FILE","w")})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":"\\ud800"})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque('+repr({'a':'x'*4096})+')).contents("urn:x")["a"]',
            'len(G().with_resource("urn:x",R.opaque('+repr({str(n):n for n in range(65)})+')).contents("urn:x"))',
            'len(G()'+'.with_resource("urn:x",R.opaque({}))'*17+'.contents("urn:x"))',
            'G(retrieve=None).with_resource("urn:x",R.opaque({"a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({})).crawl()',
            'G().get_or_retrieve("urn:x")',
            'from referencing import *','from referencing import Specification',
            'import referencing as print','from referencing import Registry as __annotations__',
            'G=2','R=2',
            'len=1\nprint(len('+simple+'))',
            'bool=1\nprint(bool('+simple+'))',
        ]
        for statement in malformed:
            src.write_text(HEADER+statement+'\n',encoding='utf-8')
            for mode in ('stdout','new','existing'):
                rust.unlink(missing_ok=True)
                if mode=='existing':rust.write_bytes(b'preserve\n')
                got=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])],folder)
                assert got.returncode!=0 and not got.stdout and b'error:' in got.stderr and b'Traceback' not in got.stderr,(statement,got.stdout,got.stderr)
                assert rust.read_bytes()==b'preserve\n' if mode=='existing' else not rust.exists()
                assert not (folder/'NEVER_FILE').exists()
                rejects+=1
        src.write_text('print(1)\n')
        bare=run([sys.executable,converter,src],folder);require(bare)
        src.write_text(HEADER+'print(1)\n')
        inert=run([sys.executable,converter,src],folder);require(inert)
        assert bare.stdout==inert.stdout and b'mod py_referencing' not in inert.stdout
    print(f"PASS referencing: {len(docs)} reference registries, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, 1 inert import check")

if __name__=='__main__':main()
