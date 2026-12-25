"""Pinned orjson 3.13.0 vs bounded native scalar serialization and parsing."""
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

PIN = "bceadfd314bd238f584fc229a4bbaf0e573597e7a026dec5429fbf29fd66c641"
ROOT = Path(__file__).resolve().parents[1]
HEADER = "import orjson as o\nfrom orjson import dumps as d,loads as l\n"

def cases():
    chars=''.join(map(chr,range(256)))+'Я🦀中\u2028\u2029\uffff\U0010ffff'
    fixed=[None,True,False,-2**63,2**64-1,-1,0,1,"",chars,'🦀'*1024,{},{"":None,"a b":chars,"num":-2**63,"yes":True,"abc":2**64-1},
           {chr(i):chr(i) for i in range(64)},{"🦀"*64:"x"*4096}]
    for item in fixed:
        yield 'print(d('+repr(item)+'))'
    for item in fixed[:10]:
        for ensure in (True,False):
            doc=' \t'+json.dumps(item,ensure_ascii=ensure)+'\r\n'
            yield 'print(l('+repr(doc)+'))'
            yield 'print(o.loads('+repr(doc.encode())+'))'
    for doc in ('-0','"\\/"','"\\uD83E\\uDD80"','"\\u0000"','"\\u007f"'):
        yield 'print(l('+repr(doc)+'))'
    rng=random.Random(13753)
    for i in range(400):
        pairs={}
        for j in range(rng.randint(0,12)):
            key=''.join(rng.choices(chars,k=rng.randint(0,20)))
            pairs[key]=rng.choice((None,True,False,rng.randint(-2**63,2**64-1),''.join(rng.choices(chars,k=rng.randint(0,40)))))
        item=rng.choice((None,True,False,rng.randint(-2**63,2**64-1),''.join(rng.choices(chars,k=rng.randint(0,96)))))
        yield 'print(o.dumps('+repr(pairs)+'))'
        yield 'print(d('+repr(item)+'))'
        doc=json.dumps(item,ensure_ascii=bool(i%2))
        yield 'print(l('+repr(doc if i%3 else doc.encode())+'))'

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
                lines += ['def first() -> str:\n    print("first")\n    return "a\\tb\\n"\n',
                          'def second() -> int:\n    print("second")\n    return -23\n',
                          'def third() -> None:\n    print("third")\n',
                          's=d({"sp ace":first(),"n":second(),"b":third()})\nprint(s,len(s),s[0],s==o.dumps({"sp ace":"a\\tb\\n","n":-23,"b":None}))\n']
            lines += [x+'\n' for x in group]
            src.write_text(''.join(lines),encoding='utf-8')
            refout=run([sys.executable,str(src)],package_env)
            assert refout.returncode==0 and not refout.stderr,refout.stderr
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)])
            assert tr.returncode==0,tr.stderr
            assert b'mod py_orjson' in rs.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,str(rs),'-o',str(binary)])
                assert built.returncode==0,built.stderr
                got=run([str(binary)],refenv|{'PATH':''})
                assert got.returncode==0 and not got.stderr and got.stdout==refout.stdout,(idx,flags,got.stderr)
                total+=len(got.stdout);digest.update(got.stdout);count+=1
        invalid=[
            "d()", "d(1,2)", "d(obj=1)", "d(1,option=2)", "d(*[1])",
            "d([])", "d(1.5)", "d(1j)", "d(b'x')", "d({'x':{}})", "d({'x':[]})",
            "d({**{}})", "d({1:2})", "d({'x':1,'x':2})", "d({'x'+'y':1})",
            "d({'x':'\\ud800'})","d({'\\ud800':1})",
            "d("+repr({'x'*257:1})+")", "d("+repr({'x':'x'*4097})+")",
            "d("+repr({str(n):n for n in range(65)})+")",
            "l()", "l('1',2)", "l(obj='1')", "l('1',option=2)", "l(*['1'])", "l('1'+'2')",
            "l('[]')", "l('{}')", "l('1.5')", "l('NaN')", "l('Infinity')",
            "l('-9223372036854775809')", "l('18446744073709551616')", "l('01')", "l('+1')",
            "l('true false')","l('')","l('\\ufeff1')","l(b'\\xff')",
            "l("+repr('"\\ud800"')+")", "l("+repr('"\\udc00"')+")", "l("+repr('"\ud800"')+")",
            "l(" + repr(' '*4096+'1') + ")",
            "d(open('MUST_NOT_EXIST','w'))","l(open('MUST_NOT_EXIST','w'))",
            "from orjson import *","from orjson import dump","import orjson as print",
            "from orjson import dumps as __builtins__","o=1","d=2",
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
        type_errors=0
        for opt in ([],['-O']):
            for value in (-2**63-1,2**64,2**127-1):
                src.write_text(HEADER+'def a() -> int:\n    print("first")\n    return '+str(value)+'\n'
                               'def b() -> int:\n    print("second")\n    return 1\nprint(d({"a":a(),"b":b()}))\n',encoding='utf-8')
                py=run([sys.executable,str(src)],package_env)
                assert py.returncode!=0 and py.stdout==b'first\nsecond\n' and py.stderr.endswith(b'TypeError: Integer exceeds 64-bit range\n'),py.stderr
                tr=run([sys.executable,str(converter),str(src),'-o',str(rs)]);assert tr.returncode==0,tr.stderr
                built=run([rustc,'--edition=2021',*opt,str(rs),'-o',str(binary)]);assert built.returncode==0,built.stderr
                got=run([str(binary)],refenv|{'PATH':''})
                assert got.returncode!=0 and got.stdout==py.stdout and got.stderr.endswith(b'TypeError: Integer exceeds 64-bit range\n'),got.stderr
                type_errors+=1
        for opt in ([],['-O']):
            src.write_text(HEADER+'def a() -> str:\n    print("first")\n    return '+repr('x'*4096)+'+"!"\n'
                           'def b() -> int:\n    print("second")\n    return 1\nprint(d({"a":a(),"b":b()}))\n',encoding='utf-8')
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)]);assert tr.returncode==0,tr.stderr
            built=run([rustc,'--edition=2021',*opt,str(rs),'-o',str(binary)]);assert built.returncode==0,built.stderr
            got=run([str(binary)],refenv|{'PATH':''})
            assert got.returncode!=0 and got.stdout==b'first\nsecond\n' and b'orjson string exceeds 4096 UTF-8 bytes' in got.stderr,got.stderr
        for code in ('print(1)\n',HEADER+'print(1)\n'):
            src.write_text(code,encoding='utf-8'); r=run([sys.executable,str(converter),str(src)])
            assert r.returncode==0 and b'mod py_orjson' not in r.stdout
            if code.startswith('print'): original=r.stdout
            else: assert r.stdout==original
    print(f'{len(entries)} scalar/map cases, {count} actual native binaries, {total} byte-identical stdout bytes, SHA256 {digest.hexdigest()}, {bad} atomic rejects, {type_errors} runtime TypeErrors, 2 runtime caps, 1 inert import check')

if __name__=='__main__':main()
