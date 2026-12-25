"""Pinned tomli-w 1.2.0 reference vs bounded native scalar serialization."""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

PIN = "188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90"
ROOT = Path(__file__).resolve().parents[1]
HEADER = "import tomli_w as t\nfrom tomli_w import dumps as d\n"

def cases():
    chars = ''.join(map(chr, range(1,256))) + '\x00Я🦀中\u2028\u2029\uffff\U0010ffff'
    yield {}
    yield {"": "", "bare-Key_09": -1, "a b": True, "1": False, "a.b": "x", "Я": chars}
    yield {chr(n): chr(n) for n in range(64)}
    yield {chr(n): chr(n) for n in range(64,128)}
    yield {"🦀"*64: "🦀"*1024, "a"*256: "x"*4096, "max": 2**127-1, "min": -2**127}
    rng=random.Random(13750)
    for i in range(500):
        pairs={}
        for j in range(rng.randint(0,20)):
            key=''.join(rng.choices(chars,k=rng.randint(0,24)))
            pairs[key]=rng.choice((True, False, rng.randint(-2**127,2**127-1),
                                   ''.join(rng.choices(chars,k=rng.randint(0,80)))))
        yield pairs

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    converter=args.converter.resolve()
    rustc=shutil.which(args.rustc);assert rustc
    refenv={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    refenv.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",PYTHONPATH=str(wheel))
    nativeenv={k:v for k,v in refenv.items() if k!='PYTHONPATH'}
    def run(argv,env=nativeenv):
        return subprocess.run(argv,env=env,cwd=folder,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    count=0; total=0; bad=0; digest=hashlib.sha256()
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);src=folder/'test.py';rs=folder/'test.rs';binary=folder/'test'
        entries=list(cases())
        # Compile and run separate bounded fixture groups under both debug and opt.
        groups=[entries[i:i+32] for i in range(0,len(entries),32)]
        for idx,group in enumerate(groups):
            lines=[HEADER]
            if idx==0:
                lines += ['def first() -> str:\n    print("first")\n    return "a\\tb\\n"\n',
                          'def second() -> int:\n    print("second")\n    return -23\n',
                          'def third() -> bool:\n    print("third")\n    return False\n',
                          's=d({"sp ace":first(),"n":second(),"b":third()})\nprint(s)\n']
            for i,entry in enumerate(group):
                fn='t.dumps' if i%2 else 'd'
                lines.append(f'print({fn}({entry!r}))\n')
            src.write_text(''.join(lines),encoding='utf-8')
            ref=run([sys.executable,str(src)],refenv)
            assert ref.returncode==0 and not ref.stderr,ref.stderr
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)])
            assert tr.returncode==0,tr.stderr
            assert b'mod py_tomli_w' in rs.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,str(rs),'-o',str(binary)])
                assert built.returncode==0,built.stderr
                got=run([str(binary)],nativeenv|{'PATH':''})
                assert got.returncode==0 and not got.stderr and got.stdout==ref.stdout,(idx,flags,got.stderr)
                total+=len(got.stdout);digest.update(got.stdout);count+=1
        invalid=[
            "d()", "d({}, {})", "d(obj={})", "d({},multiline_strings=False)", "d(*[{}])", "d({**{}})",
            "d({'x':1,'x':2})", "d({1:2})", "d({'x':1.5})", "d({'x':None})", "d({'x':[]})",
            "d({'x':{}})", "d({'x':1j})", "d({'x':b'x'})", "d({'x':'\\ud800'})","d({'\\ud800':1})",
            "d({'abc'+'def':1})", "d({str(1):1})", "t.dump({},open('MUST_NOT_EXIST','w'))",
            "d({'x':open('MUST_NOT_EXIST','w')})", "from tomli_w import *","from tomli_w import dump",
            "from tomli_w import dumps as __builtins__", "import tomli_w as print", "d=1","t=1",
            "d("+repr({'x'*257:1})+")",
            "d("+repr({'x':'x'*4097})+")","d("+repr({str(n):n for n in range(65)})+")",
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
            src.write_text(HEADER+'def a() -> str:\n    print("first")\n    return '+repr('x'*4096)+'+"!"\n'
                           'def b() -> int:\n    print("second")\n    return 1\nprint(d({"a":a(),"b":b()}))\n',encoding='utf-8')
            tr=run([sys.executable,str(converter),str(src),'-o',str(rs)])
            assert tr.returncode==0,tr.stderr
            built=run([rustc,'--edition=2021',*opt,str(rs),'-o',str(binary)]); assert built.returncode==0,built.stderr
            got=run([str(binary)],nativeenv|{'PATH':''})
            assert got.returncode!=0 and got.stdout==b'first\nsecond\n' and b'tomli_w string exceeds' in got.stderr,got.stderr
        for code in ('print(1)\n',HEADER+'print(1)\n'):
            src.write_text(code,encoding='utf-8'); r=run([sys.executable,str(converter),str(src)])
            assert r.returncode==0 and b'mod py_tomli_w' not in r.stdout
            if code.startswith('print'): original=r.stdout
            else: assert r.stdout==original
    print(f'{len(entries)} dictionaries, {count} actual native binaries, {total} byte-identical stdout bytes, SHA256 {digest.hexdigest()}, {bad} atomic rejects, 2 runtime caps, 1 inert import check')

if __name__=='__main__':main()
