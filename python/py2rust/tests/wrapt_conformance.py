"""Pinned wrapt 2.5.2 reference-only comparison with actual Rust executables."""
import argparse
import hashlib
import os
import pathlib
import random
import shutil
import subprocess as sub
import sys
import tempfile

WHEEL_SHA = '61eb54e9540ea522c2c4752a57549a83d3c67e6704ed708403d28e067aaf90f0'
PREFIX = """from wrapt import ObjectProxy as P
import wrapt as W
from heapq import heappush, heappop
"""

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=pathlib.Path,required=True)
    p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc',default='rustc')
    opt=p.parse_args()
    assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
    wheel=opt.reference.resolve()
    assert wheel.name=='wrapt-2.5.2-py3-none-any.whl' and hashlib.sha256(wheel.read_bytes()).hexdigest()==WHEEL_SHA
    rustc=pathlib.Path(shutil.which(opt.rustc)).resolve();conv=opt.converter.resolve()
    native={'PATH':'','LC_ALL':'C.UTF-8','TERM':'dumb'};refenv={**native,'PYTHONPATH':str(wheel),'PYTHONUTF8':'1'}
    def run(argv,cwd,env):return sub.run(list(map(str,argv)),cwd=cwd,env=env,stdin=sub.DEVNULL,capture_output=True,timeout=60)
    base=PREFIX+'''def seen(text: str) -> str:
    print("seen")
    return text
v=P(seen("Привет😀\\x00\\x1b[31m{a}")).__wrapped__
print(v,len(v),bool(v))
source=[1,3,7]
alias=P(source).__wrapped__
heappush(alias,0)
print(source,alias)
heappush(source,-3)
print(source,alias)
source=[8]
print(source,alias)
again=P(alias).__wrapped__
print(heappop(again),alias)
print(False and bool(P(OVER_TEXT).__wrapped__))
print(True or bool(P(OVER_LIST).__wrapped__))
'''.replace('OVER_TEXT',repr('a'*65537)).replace('OVER_LIST',repr([1]*4097))
    values=['','\x00','\n\r\t\x07\x08\x0b\x0c\x7f','\x1b[31mred\x1b[0m','<red>x</red>','{x} {{}} {}','Привет 😀','e\u0301','\u0080','\U0010ffff','a'*65536,'Ж'*32768,'😀'*16384,False,True,0,1,-1,-2**127,2**127-1,[],[1,-2,2**127-1],[0]*4096]
    for i,v in enumerate(values):
        target='P' if i%2 else 'W.ObjectProxy'
        base+=f'print({target}({v!r}).__wrapped__)\n'
    rng=random.Random(128);alphabet=['a','\x00','\r','\n','\t','\x1b[0m','😀','Ж','\u0301','{}','{a}','\u007f','\u0080','\U0010ffff']
    sources=[base]
    for n in range(8):
        source=PREFIX
        for i in range(50):
            k=i%4
            if k==0:v=''.join(rng.choice(alphabet) for _ in range(rng.randrange(80)))
            elif k==1:v=rng.randrange(-2**127,2**127)
            elif k==2:v=bool(rng.randrange(2))
            else:v=[rng.randrange(-2**127,2**127) for _ in range(rng.randrange(20))]
            target='P' if i%2 else 'W.ObjectProxy';source+=f'print({target}({v!r}).__wrapped__)\n'
        sources.append(source)
    runs=stdout=atomic=runtime=unused=0
    with tempfile.TemporaryDirectory(prefix='aor-wrapt-') as tmp:
        d=pathlib.Path(tmp);path=d/'test.py';rs=d/'test.rs'
        for source in sources:
            path.write_text(source);r=run([sys.executable,conv,path,'-o',rs],d,native);assert r.returncode==0,r.stderr
            ref=run([sys.executable,'-S',path],d,refenv);assert ref.returncode==0 and not ref.stderr,ref.stderr
            for mode,flags in [('debug',[]),('optimized',['-O'])]:
                exe=d/mode;c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
                got=run([exe],d,native);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(mode,got.stderr,ref.stderr);runs+=1;stdout+=len(got.stdout)
        bad=[
            'stored=P(1)', 'print(P)', 'P(1)', 'P().__wrapped__','P(1,2).__wrapped__','P(wrapped=1).__wrapped__',
            'P(*[1]).__wrapped__','P(1,**{}).__wrapped__','P(None).__wrapped__','P(1.0).__wrapped__','P(1j).__wrapped__',
            'P(b"x").__wrapped__','P([True]).__wrapped__','P(["x"]).__wrapped__','P({}).__wrapped__','P((1,2)).__wrapped__',
            'P([1]).append(2)','P(1).__class__','P(1).__wrapped__=2','del P(1).__wrapped__',
            'from wrapt import *','from wrapt import BaseObjectProxy','import wrapt.wrappers','from wrapt.wrappers import ObjectProxy',
            'import wrapt as print','from wrapt import ObjectProxy as __annotations__','P=2','def f(P: int)->int:\n    return P',
            'P(open("MUST_NOT_EXIST","w")).__wrapped__','import wrapt as _private','from wrapt import ObjectProxy as _proxy',
        ]
        for stmt in bad:
            path.write_text(PREFIX+stmt+'\n');rs.write_bytes(b'old')
            for flags in ([],['-o',rs]):
                result=run([sys.executable,conv,path,*flags],d,native)
                assert result.returncode!=0 and result.stdout==b'' and b'error:' in result.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(stmt,result.stderr);atomic+=1
        for value,diagnostic in [('a'*65537,b'65536-byte string subset'),('Ж'*32769,b'65536-byte string subset'),('😀'*16385,b'65536-byte string subset'),([0]*4097,b'4096-item list subset')]:
            path.write_text(PREFIX+f'print(P({value!r}).__wrapped__)\n');t=run([sys.executable,conv,path,'-o',rs],d,native);assert t.returncode==0,t.stderr
            for mode,flags in [('debug',[]),('optimized',['-O'])]:
                exe=d/mode;c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
                got=run([exe],d,native);assert got.returncode!=0 and not got.stdout and diagnostic in got.stderr,got.stderr;runtime+=1
        path.write_text('print(1)\n');plain=run([sys.executable,conv,path],d,native)
        for imports in ('import wrapt\n','from wrapt import ObjectProxy as P\n',PREFIX):
            path.write_text(imports+'print(1)\n');got=run([sys.executable,conv,path],d,native)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_wrapt' not in got.stdout;unused+=1
    print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),'400 randomized values plus boundary/alias/evaluation cases, exact CPython output from real Rust debug/optimized')

if __name__=='__main__':main()
