"""Conformance for the bounded json5 0.17.3 native object subset."""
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

ROOT=Path(__file__).resolve().parents[1]
PIN="2c8b22a893c35cd6a3c5ccbf1dd1c7d02c25dc1b5897fea658f9bf08c2e05f9a"
MIN,MAX=-(1<<127),(1<<127)-1
HEADER="import json5 as j\nfrom json5 import loads as l\n"
ALPHABET=''.join(chr(c) for c in range(256))+'Яёé😃🌌\U0010ffff\u2028\u2029\ufeff'
def quote(value,delim,escape):
    out=[delim]
    for c in value:
        if c in ("'",'"','\\','/') and (c==delim or c=='\\' or escape):
            out.append('\\'+c)
        elif ord(c)<32 or escape and 127<=ord(c)<=65535:
            out.append(f"\\u{ord(c):04x}")
        else:
            out.append(c)
    return ''.join(out)+delim
def docs():
    result=[
        (" /* head */ {}// tail",[]),
        (" // leading\r\n{a:+12, b:'http://тест/😀', c:true,}",['a','b','c']),
        ("{a: /* x */ -170141183460469231731687303715884105728, b:+170141183460469231731687303715884105727,}",['a','b']),
        (r'''{x:"a\'b\"\\\u0041", y:'a\"b\'\\\u0020', z:"\n\r\b\f\t\/",}''',['x','y','z']),
        ("{ 'x': 'quote\"', $foo:1, _k0: false, null: null, }",['x','$foo','_k0','null']),
        ("{a: true, // comment\u2028 b: false, // second\u2029 c: null,}",['a','b','c']),
        ('''{ "":null, 'a/*x*/b':"// text", 'a//x':"/* block */", "x": -0, }''',['','a/*x*/b','a//x','x']),
        ("{"+','.join(f"k{i}:{i}" for i in range(64))+",}",[f'k{i}' for i in range(64)]),
        ("{a:'"+'x'*4090+"'}",['a']),
        ]
    rng=random.Random(995083)
    pad=[""," ","\t\r\n","/* punctuation: {}[]\x00😀, */","// punctuation // {} ]\n","// line\r"," // ls\u2028"," // ps\u2029"]
    for i in range(256):
        pairs=[]; keys=[]
        for k in range(rng.randrange(0,7)):
            key=f"K{k}" if rng.randrange(3)==0 else f"{k}-"+''.join(rng.choices(ALPHABET,k=rng.randrange(0,25)))
            key_src=key if key.startswith("K") and rng.randrange(2)==0 else quote(key,rng.choice(["'",'"']),bool(rng.randrange(2)))
            token=rng.randrange(4)
            if token==0: value='null'
            elif token==1: value=rng.choice(['true','false'])
            elif token==2:
                n=rng.randrange(MIN,MAX+1);value=('+' if n>=0 and rng.randrange(2) else '')+str(n)
            else: value=quote(''.join(rng.choices(ALPHABET,k=rng.randrange(0,50))),rng.choice(["'",'"']),bool(rng.randrange(2)))
            pairs.append(rng.choice(pad)+key_src+rng.choice(pad)+':'+rng.choice(pad)+value+rng.choice(pad))
            keys.append(key)
        doc=rng.choice(pad)+'{'+','.join(pairs)+(',' if pairs and rng.randrange(2) else '')+rng.choice(pad)+'}'+rng.choice(pad)
        assert len(doc.encode('utf-8'))<=4096
        result.append((doc,keys))
    return result

def scenario(items):
    code=[HEADER]
    for i,(doc,keys) in enumerate(items):
        load='j.loads' if i%2 else 'l'
        code.append(f"print(len({load}({doc!r})),bool({load}({doc!r})))")
        for key in keys:
            code.append(f"print({load}({doc!r})[{key!r}])")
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
    cases=docs();total=runs=rejects=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-json5-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import json5,sys; print(json5.__version__); assert sys.argv[1] in json5.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'0.17.3\n'
        for i in range(0,len(cases),8):
            src.write_text(scenario(cases[i:i+8]),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_json5' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        outside = (
            '', '[]', '1','null','"str"','{a:1,a:2}','{a:1,"\\u0061":2}',
            '{a:1.5}','{a:1e9}','{a:01}','{a:+01}','{a:0x10}','{a:NaN}','{a:Infinity}',
            '{a:[1]}','{a:{b:1}}','{,}','{a:1,,}','{a:1} tail',
            '{a:"\\ud800"}','{a:"\\udc00"}','{a:"\\ud83d\\ude00"}','{a:"\x01"}','{a:"\\q"}','{a:"\\x20"}','{a:"\\v"}','{a:"\\0"}',
            '{a:1/*x*/2}','{a: - 1}','{a:1//x}','{a:1}/*','{é:1}','{a\\u0062:1}','{a\v:1}',
            '{a:170141183460469231731687303715884105728}','{a:-170141183460469231731687303715884105729}',
            '{a:"'+'x'*4096+'"}','{'+','.join(f'k{i}:0' for i in range(65))+'}', '{a:['*1000,
        )
        operations=[f"len(l({x!r}))" for x in outside]+[
            'l()','l("{}",1)','l(s="{}")','l("{}",allow_duplicate_keys=False)','l("{}",parse_int=int)',
            'len(l(b"{}"))','l("{}")','l("{}")["missing"]','l("{a:1}")[0]','l("{a:1}").get("a")',
            'k="a"\nl("{a:1}")[k]','x="{}"\nlen(l(x))','j.load("MUST_NOT_EXIST")','j.dumps({})','from json5 import *',
            'from json5 import load','import json5 as print','from json5 import loads as __builtins__','l=2','j=2',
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
        for header in ('import json5\n','import json5 as J\n','from json5 import loads\n','from json5 import loads as L\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_json5' not in b.stdout
    print(f'PASS json5: {len(cases)} reference objects, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
