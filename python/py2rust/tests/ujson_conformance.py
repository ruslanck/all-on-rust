"""Pinned UltraJSON 6.1.0 versus independently compiled flat-object Rust subset."""
from __future__ import annotations
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

PIN="bc8678ee265df15562b382d6a446bc0e5712f41b08e5ff59fd4ae9e28c7ed4e0"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import ujson as u\nfrom ujson import dumps as d, loads as l\n"
ALPHABET=''.join(chr(c) for c in range(256))+'Яёé😃🌌\U0010ffff\u2028\u2029\ufeff'
MIN, MAX=-(1<<127),(1<<127)-1

def documents():
    fixed=[{},{"":None},{"a":True,"b":False,"n":MIN,"m":MAX,"x":0},
           {"/ключ😃": "/\\\"<> &\u007f\u0080\u2028\u2029\x00\t\n"},
           {ALPHABET:ALPHABET}, {"x":"a"*4095},
           {str(i):i for i in range(64)},{"7":"empty", " ":"","\x00":"\x00"}]
    rng=random.Random(4379)
    for i in range(180):
        d={}
        for j in range(rng.randrange(0,7)):
            key=str(j)+''.join(rng.choices(ALPHABET,k=rng.randrange(0,25)))
            token=rng.randrange(5)
            if token==0: value=None
            elif token==1: value=bool(rng.randrange(2))
            elif token==2: value=rng.randrange(MIN,MAX+1)
            else:
                value=''.join(rng.choices(ALPHABET,k=rng.randrange(0,50)))
                if token==4: value+=''.join(chr(x) for x in (0x10000+rng.randrange(0x100000),0x100+rng.randrange(0xd600)))
            d[key]=value
        fixed.append(d)
    return fixed

def scenario(items):
    code=[HEADER]
    for i,dct in enumerate(items):
        for a,b in itertools.product((True,False),repeat=2):
            dump="u.dumps" if i%2 else "d"
            code.append(f"print({dump}({dct!r},ensure_ascii={a},escape_forward_slashes={b}))")
        # Independent valid standard JSON source, both raw and escaped Unicode.
        source=json.dumps(dct,ensure_ascii=bool(i%2),separators=(', ',': '))
        if len(source.encode())<=4096:
            source= ('\t \r\n'+source+' \t') if len(source.encode())<=4090 else source
            load="u.loads" if i%2 else "l"
            code.append(f"print(len({load}({source!r})),bool({load}({source!r})))")
            for key in dct:
                code.append(f"print({load}({source!r})[{key!r}])")
    # Edge of valid parsing syntax not normally emitted by JSON serializer.
    code.append("print(l('{\"x\":-0,\"y\":\"\\\\uD83D\\\\uDE00\\\\/\\\\u007F\"}')[\"x\"],l('{\"x\":-0,\"y\":\"\\\\uD83D\\\\uDE00\\\\/\\\\u007F\"}')[\"y\"])")
    return '\n'.join(code)+'\n'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN,"wrong reference wheel"
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r): assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=documents();total=0;runs=0;rejects=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-ujson-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        # Copy only the pinned native extension, not arbitrary archive paths or scripts.
        name="ujson.cpython-312-x86_64-linux-gnu.so"
        with zipfile.ZipFile(wheel) as z:
            info=z.getinfo(name)
            assert not stat.S_ISLNK(info.external_attr>>16) and info.file_size < 10*1024*1024
            (ref/name).write_bytes(z.read(name))
        refenv=env|{"PYTHONPATH":str(ref)}
        probe=run([sys.executable,'-S','-c',"import ujson,sys; print(ujson.__version__); assert sys.argv[1] in ujson.__file__",ref],folder,refenv);require(probe);assert probe.stdout==b'6.1.0\n'
        for i in range(0,len(docs),8):
            src.write_text(scenario(docs[i:i+8]),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_ujson' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        outside = (
            '', '[]', '1','null','"str"','{"a":1,"a":2}','{"a":1,"\\u0061":2}',
            '{"a":1.5}','{"a":1e9}','{"a":01}','{"a":+1}','{"a":NaN}','{"a":Infinity}',
            '{"a":[1]}','{"a":{"b":1}}','{"a":1,}','{"a":1} tail',
            '{"a":"\\ud800"}','{"a":"\\udc00"}','{"a":"\x01"}','{"a":"\\q"}',
            '{"x":170141183460469231731687303715884105728}',
            '{"x":-170141183460469231731687303715884105729}',
            '{"a":"'+'x'*4096+'"}','{'+','.join(f'"{i}":0' for i in range(65))+'}',
            '{"a":[ '*1000,'{"a":"\\uD800\\u1234"}',
        )
        operations=[f"len(l({x!r}))" for x in outside]+[
            'd()', 'd({},1)', 'd([1])', 'd(1)', 'd({1:"a"})', 'd({"a":1,"a":2})',
            'd({"a":1.5})','d({"a":1+2})','d({"a":-True})','d({"a":{}})','d({"a":[]})',
            'd({"a":b"a"})','d({"a":"\\ud800"})','d({"\\udc00":0})',
            'd({"x":170141183460469231731687303715884105728})',
            'd({"x":-170141183460469231731687303715884105729})',
            'd({"a":'+repr('x'*4096)+'})',
            'd('+repr({str(i):0 for i in range(65)})+')',
            'd({}, ensure_ascii=1)','d({},escape_forward_slashes=1)',
            'd({},indent=2)','d({},sort_keys=True)','d({},encode_html_chars=True)',
            'd(**{})', 'd({**{}})','x=1\nd({"a":x})',
            'l("{}")','l("{}")["missing"]','l("{\\"a\\":1}")[0]',
            'l("{\\"a\\":1}").get("a")','l("{\\"a\\":1}",1)["a"]','len(l(b"{}"))','len(l(s="{}"))',
            'x="{}"\nlen(l(x))','u.load("MUST_NOT_EXIST")','u.dump({},"MUST_NOT_EXIST")',
            'd({"a":open("MUST_NOT_EXIST","w")})','from ujson import *','from ujson import load',
            'import ujson as print','from ujson import loads as __builtins__','d=2','u=2',
            'len=1\nprint(len(l("{}")))','bool=1\nprint(bool(l("{}")))','__annotations__=False\nx:int=1',
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt,arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in ('import ujson\n','import ujson as U\n','from ujson import dumps\n','from ujson import loads as L\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_ujson' not in b.stdout
    print(f'PASS ujson: {len(docs)} reference dictionaries, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
