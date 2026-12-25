"""Conformance for the bounded decorator 5.3.2 native static wrapper.

The pinned pure wheel is an explicit reference only. The translator parses
fixture source as data; only synthetic fixtures execute against the oracle.
"""
import argparse
import hashlib
import os
from pathlib import Path
import random
import shutil
import subprocess as sub
import sys
import tempfile

WHEEL_SHA = 'd3fb2a434ac31e231d14175ecbda823d83f26b7e45270cd7cd4d0350264b79e2'
PREFIX = 'from decorator import decorator as D\nfrom inspect import signature as S\n'
MODPREFIX = 'import decorator as M\nfrom inspect import signature as S\n'
BASE = PREFIX + '''def caller(fn,x: int)->int:
    return fn(x)
@D(caller)
def f(x: int)->int:
    return x
'''
MIN = -(1 << 127)
MAX = (1 << 127)-1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--converter', type=Path, default=Path(__file__).resolve().parents[1]/'py2rust.py')
    parser.add_argument('--rustc', default='rustc')
    a=parser.parse_args();wheel=a.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==WHEEL_SHA
    converter=a.converter.resolve();rustc=Path(shutil.which(a.rustc)).resolve()
    native={'PATH':'/nonexistent','LC_ALL':'C.UTF-8'}
    oracle={**native,'PYTHONUTF8':'1','PYTHONPATH':str(wheel)}
    build={**native,'PATH':os.environ.get('PATH','')}
    counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
    rng=random.Random(129)
    fixtures = [PREFIX+'''def seen(x: int)->int:
    print("seen",x)
    return x
def caller(fn,x: int,y: int)->int:
    print("caller",x,y)
    if x==0:
        return 0
    return fn(x+1,y)+fn(y,x)
@D(caller)
def f(x: int,y: int)->int:
    print("target",x,y)
    return x-y
def helper(x: int,y: int)->int:
    return f(x,y)
print(helper(seen(4),seen(2)))
print(f(0,5))
print(str(S(f)))
if False:
    print(f(5,6))
''', MODPREFIX+'''def caller(fn)->int:
    return fn()+1
@M.decorator(caller)
def f()->int:
    return -170141183460469231731687303715884105728
print(f(),str(S(f)))
''', PREFIX+'''def caller(fn,x: int)->int:
    print("wrapper",x)
    ans=0
    for i in range(3):
        if i==1:
            continue
        ans += fn(x+i)
    return ans
@D(caller)
def f(x: int)->int:
    print("original",x)
    return 2*x-1
for i in range(5):
    print(f(i))
''', PREFIX+'''def caller(fn,x: int)->int:
    return fn(x)
@D(caller)
def f(x: int)->int:
    return x
print(f(-170141183460469231731687303715884105728))
print(f(170141183460469231731687303715884105727))
_aor_decorated_original=17
print(_aor_decorated_original)
''', PREFIX+'''def caller(fn,x: int)->int:
    return 4
@D(caller)
def f(x: int)->int:
    print("never")
    return x
print(f(100))
''']
    random_cases=0
    for arity in (1,2,3,4):
        names=['a','b','c','d'][:arity]
        params=', '.join(x+': int' for x in names)
        namestr=', '.join(names)
        expr=' + '.join(f'{i+1}*{n}' for i,n in enumerate(names))
        fncall=', '.join(reversed(names))
        pre = (PREFIX if arity%2 else MODPREFIX) + f'def caller(fn,{params})->int:\n    return fn({fncall})-fn({namestr})+3\n' + ('@D(caller)\n' if arity%2 else '@M.decorator(caller)\n')+f'def f({params})->int:\n    return {expr}\nprint(str(S(f)))\n'
        values=[tuple(rng.randint(-10**16,10**16) for _ in names) for _ in range(150)]
        random_cases += len(values)
        for k in range(0,len(values),50):
            fixtures.append(pre+''.join('print(f('+','.join(map(str,v))+'))\n' for v in values[k:k+50]))
    for prefix,name in [('import decorator\n','decorator.decorator'),('from decorator import decorator\n','decorator')]:
        fixtures.append(prefix+f'def caller(fn,x: int)->int:\n    return fn(x)+1\n@{name}(caller)\ndef f(x: int)->int:\n    return x\nprint(f(1))\n')

    bad=[]
    for src,dst in (
       ('@D(caller)','@D(caller, kwsyntax=True)'),('@D(caller)','@D()'),('@D(caller)','@D(caller,1)'),
       ('@D(caller)','@D'),('@D(caller)','@D(caller)\n@D(caller)'),('@D(caller)','@D(another)'),
       ('def f(x: int)->int:', 'def f(x: int=0)->int:'),('def f(x: int)->int:', 'def f(x: int,/)->int:'),
       ('def f(x: int)->int:', 'def f(*,x: int)->int:'),('def f(x: int)->int:', 'def f(*x: int)->int:'),
       ('def f(x: int)->int:', 'def f(x: float)->int:'),('def f(x: int)->int:', 'def f(y: int)->int:'),
       ('def caller(fn,x: int)->int:', 'def caller(fn: int,x: int)->int:'),
       ('def caller(fn,x: int)->int:', 'def caller(fn,x: int)->str:'),
       ('return fn(x)','return fn(x=2)'),('return fn(x)','return fn(*[x])'),('return fn(x)','return fn()'),
       ('return fn(x)','return fn(True)'),('return fn(x)','return fn'),('return fn(x)','return f(x)'),
       ('return fn(x)','return caller(fn,x)'),('return fn(x)','fn=2\n    return x'),
       ('return fn(x)','saved=fn\n    return x'),('return fn(x)','return fn(open("MUST_NOT_EXIST","w"))'),
       ('return x\n','return f(x)\n')):
        bad.append(BASE.replace(src,dst,1))
    bad += [BASE+t+'\n' for t in ('caller(1,2)','caller=1','x=caller','x=D(caller)','__builtins__=1','__annotations__=1','int=1','f(x=1)','f(1,2)','f(True)','f.__wrapped__','x=f')]
    bad += [PREFIX+t+'\n' for t in ('D()','D(2)','from decorator import decorate','from decorator import *','import decorator as print','from decorator import decorator as __annotations__')]
    with tempfile.TemporaryDirectory(prefix='aor-decorator-') as tmp:
        d=Path(tmp)
        def run(cmd,env=native):return sub.run(list(map(str,cmd)),cwd=d,env=env,stdin=sub.DEVNULL,capture_output=True,timeout=180)
        def binaries(source):
            path=d/'fixture.py';path.write_text(source)
            rs=d/'native.rs';p=run([sys.executable,converter,path,'-o',rs]);assert p.returncode==0,p.stderr
            result=[]
            for mode in ('debug','opt'):
                exe=d/mode;r=run([rustc,'--edition=2021',*([] if mode=='debug' else ['-O']),rs,'-o',exe],build)
                assert r.returncode==0,r.stderr;result.append(exe)
            return path,result
        for source in fixtures:
            path,exes=binaries(source);ref=run([sys.executable,'-S',path],oracle)
            assert ref.returncode==0 and not ref.stderr,ref.stderr
            path.unlink()
            for exe in exes:
                got=run([exe]);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(got.stderr,got.stdout[-300:],ref.stdout[-300:])
                counts['runs']+=1;counts['stdout']+=len(got.stdout)
        for source in bad:
            path=d/'bad.py';path.write_text(source);dst=d/'existing.rs'
            prior=b'// sentinel\n'
            for mode in ('stdout','new','existing'):
                if dst.exists():dst.unlink()
                if mode=='existing':dst.write_bytes(prior)
                r=run([sys.executable,converter,path,*([] if mode=='stdout' else ['-o',dst])])
                assert r.returncode!=0 and not r.stdout and b'bad.py:' in r.stderr,(source,r)
                assert dst.read_bytes()==prior if mode=='existing' else not dst.exists()
                assert not (d/'MUST_NOT_EXIST').exists()
                counts['atomic']+=1
        for source in (BASE.replace('return x\n','return x+1\n')+f'print(f({MAX}))\n',
                       BASE.replace('return x\n','return x-1\n')+f'print(f({MIN}))\n'):
            path,exes=binaries(source)
            for exe in exes:
                r=run([exe]);assert r.returncode!=0 and not r.stdout and b'fixture.py:' in r.stderr,r
                counts['runtime']+=1
        path=d/'fixture.py'
        path.write_text('print(1)\n');ref=run([sys.executable,converter,path])
        for prefix in ('import decorator\n','from decorator import decorator as D\n','import decorator as M\n'):
            path.write_text(prefix+'print(1)\n');r=run([sys.executable,converter,path])
            assert r.returncode==ref.returncode==0 and r.stdout==ref.stdout;counts['unused']+=1
    print(counts,random_cases,'randomized calls, exact actual CPython and native debug/optimized outputs')

if __name__=='__main__':main()
