"""Pinned msgspec 0.23.0 vs bounded native JSON scalar/list encode/decode."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import zipfile

PIN = "c08f294663135183bd633efd843645687285a445054a876c37506d4e9de7d80b"
ROOT = Path(__file__).resolve().parents[1]
HEADER = "import msgspec as m\nimport msgspec.json\nimport msgspec.json as j\nfrom msgspec import json as jj\nfrom msgspec.json import encode as e,decode as d\n"

def cases():
    chars=''.join(map(chr,range(256)))+'Я🦀中\u2028\u2029\uffff\U0010ffff'
    fixed=[None,True,False,-2**127,2**127-1,-1,0,1,"",chars,'🦀'*1024,[],[1,2,-2**127,2**127-1],[0]*4096]
    for item in fixed:
        yield 'print(e('+repr(item)+'))'
    types={int:'int', bool:'bool', str:'str', list:'list[int]'}
    for item in fixed[:13]:
        for ensure in (True,False):
            doc=' \t'+json.dumps(item,ensure_ascii=ensure)+'\r\n'
            if len(doc.encode())>4096:continue
            yield 'print(d('+repr(doc)+'))'
            yield 'print(j.decode('+repr(doc.encode())+'))'
            if type(item) in types:
                yield 'print(jj.decode('+repr(doc)+',type='+types[type(item)]+'))'
    for doc in ('-0','"\\/"','"\\uD83E\\uDD80"','"\\u0000"','"\\u007f"','[ \r-0 , 1, -2 ]'):
        yield 'print(d('+repr(doc)+'))'
    rng=random.Random(13756)
    for i in range(400):
        values=[rng.randint(-2**127,2**127-1) for _ in range(rng.randint(0,12))]
        item=rng.choice((None,True,False,rng.randint(-2**127,2**127-1),''.join(rng.choices(chars,k=rng.randint(0,96)))))
        yield 'print(msgspec.json.encode('+repr(values)+'))'
        yield 'print(m.json.encode('+repr(item)+'))'
        doc=json.dumps(item,ensure_ascii=bool(i%2))
        yield 'print(d('+repr(doc if i%3 else doc.encode())+'))'
        yield 'print(d('+repr(json.dumps(values).encode())+',type=list[int]))'
        if type(item) in types:
            yield 'print(d('+repr(doc)+',type='+types[type(item)]+'))'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    converter=args.converter.resolve(); rustc=shutil.which(args.rustc);assert rustc
    refenv={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    refenv.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,env=refenv):
        return subprocess.run(argv,env=env,cwd=folder,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    count=0; total=0; bad=0; digest=hashlib.sha256()
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);src=folder/'test.py';rs=folder/'test.rs';binary=folder/'test'
        ref=folder/'reference'
        with zipfile.ZipFile(wheel) as z: z.extractall(ref)
        package_env=refenv|{'PYTHONPATH':str(ref)}
        entries=list(cases())
        groups=[entries[i:i+48] for i in range(0,len(entries),48)]
        for idx,group in enumerate(groups):
            lines=[HEADER]
            if idx==0:
                lines += ['def first() -> int:\n    print("first")\n    return -23\n',
                          'def second() -> int:\n    print("second")\n    return 17\n',
                          'def third() -> None:\n    print("third")\n',
                          's=e([first(),second()])\nprint(s,len(s),s[0],s==e([-23,17]))\nprint(e(third()))\n',
                          'a=d(b"[1,2,3]",type=list[int])\nb=a\nprint(a,b,e(b),len(a),a[-1])\nprint(e(d(b"[-1,0]")))\n']
            lines += [x+'\n' for x in group]
            src.write_text(''.join(lines),encoding='utf-8')
            refout=run([sys.executable,str(src)],package_env)
            assert refout.returncode==0 and not refout.stderr,refout.stderr
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)])
            assert tr.returncode==0,tr.stderr
            assert b'mod py_msgspec' in rs.read_bytes() or b'mod py_simplejson' in rs.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,str(rs),'-o',str(binary)])
                assert built.returncode==0,built.stderr
                got=run([str(binary)],refenv|{'PATH':''})
                assert got.returncode==0 and not got.stderr and got.stdout==refout.stdout,(idx,flags,got.stderr)
                total+=len(got.stdout);digest.update(got.stdout);count+=1
        invalid=[
            "e()", "e(1,2)", "e(obj=1)", "e(1,order='sorted')", "e(*[1])",
            "e(1.5)", "e(1j)", "e(b'x')", "e({'x':1})", "e([True])","e([1,'x'])","e([[1]])",
            "e('\\ud800')","e("+repr('x'*4097)+")",
            "e("+repr([0]*4097)+")",
            "d()", "d('1',2)", "d(buf='1')", "d('1',strict=False)", "d(*['1'])", "d('1'+'2')",
            "d('{}')", "d('[1,true]')", "d('[[]]')", "d('1.5')", "d('NaN')", "d('Infinity')",
            "d('-170141183460469231731687303715884105729')", "d('170141183460469231731687303715884105728')",
            "d('01')", "d('+1')", "d('true false')","d('')","d('\\ufeff1')","d(b'\\xff')",
            "d("+repr('"\\ud800"')+")", "d("+repr('"\\udc00"')+")", "d("+repr('"\ud800"')+")",
            "d(" + repr(' '*4096+'1') + ")",
            "d('true',type=int)", "d('1',type=bool)", "d('1',type=str)", "d('1',type=list[int])",
            "d('1',type=float)", "d('1',type=None)", "d('1',type=int,strict=True)", "d('[]',type=list[str])",
            "d('1',type=int,type=int)", "d('1',type='int')","m.encode(1)","m.json.Encoder()",
            "e(open('MUST_NOT_EXIST','w'))","d(open('MUST_NOT_EXIST','w'))",
            "from msgspec import *","from msgspec import encode","from msgspec.json import *",
            "from msgspec.json import Encoder","import msgspec as print",
            "from msgspec.json import encode as __builtins__","m=1","e=2",
        ]
        for stmt in invalid:
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for existing in (False,True):
                if rs.exists():rs.unlink()
                if existing:rs.write_bytes(b'preserved')
                result=run([sys.executable,str(converter),str(src),'-o',str(rs)])
                assert result.returncode!=0 and not result.stdout and b'Traceback' not in result.stderr,stmt
                assert not (folder/'MUST_NOT_EXIST').exists()
                assert rs.read_bytes()==b'preserved' if existing else not rs.exists()
                bad+=1
        for opt in ([],['-O']):
            src.write_text(HEADER+'def a() -> str:\n    print("first")\n    return '+repr('x'*4096)+'+"!"\nprint(e(a()))\n',encoding='utf-8')
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)]);assert tr.returncode==0,tr.stderr
            built=run([rustc,'--edition=2021',*opt,str(rs),'-o',str(binary)]);assert built.returncode==0,built.stderr
            got=run([str(binary)],refenv|{'PATH':''})
            assert got.returncode!=0 and got.stdout==b'first\n' and b'msgspec string exceeds 4096 UTF-8 bytes' in got.stderr,got.stderr
            src.write_text(HEADER+'a='+repr([0]*4097)+'\nprint(e(a))\n',encoding='utf-8')
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)]);assert tr.returncode==0,tr.stderr
            built=run([rustc,'--edition=2021',*opt,str(rs),'-o',str(binary)]);assert built.returncode==0,built.stderr
            got=run([str(binary)],refenv|{'PATH':''})
            assert got.returncode!=0 and got.stdout==b'' and b'msgspec list exceeds 4096 elements' in got.stderr,got.stderr
        for code in ('print(1)\n',HEADER+'print(1)\n'):
            src.write_text(code,encoding='utf-8'); r=run([sys.executable,str(converter),str(src)])
            assert r.returncode==0 and b'mod py_msgspec' not in r.stdout
            if code.startswith('print'): original=r.stdout
            else: assert r.stdout==original
    print(f'{len(entries)} scalar/list cases, {count} actual native binaries, {total} byte-identical stdout bytes, SHA256 {digest.hexdigest()}, {bad} atomic rejects, 4 runtime caps, 1 inert import check')

if __name__=='__main__':main()
