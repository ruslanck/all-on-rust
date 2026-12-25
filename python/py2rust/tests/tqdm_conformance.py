"""Conformance of the bounded disabled tqdm 4.70.2 native subset.

The official pure wheel is an explicit hash-pinned reference only; synthetic
fixtures run on CPython and compare exact bytes with separate Rust executables.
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

SHA='5420da0446299e28e4ffacbf567e78f76c304202c830ce2d8333284137ec592e'
PREFIX='import tqdm as Q\nfrom tqdm import tqdm as T\n'
MIN=-(1<<127);MAX=(1<<127)-1


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',required=True,type=Path)
    p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc',default='rustc')
    args=p.parse_args();wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==SHA
    converter=args.converter.resolve();rustc=Path(shutil.which(args.rustc)).resolve()
    native={'PATH':'/nonexistent','LC_ALL':'C.UTF-8'}
    oracle={**native,'PYTHONUTF8':'1','PYTHONPATH':str(wheel)}
    build={**native,'PATH':os.environ.get('PATH','')}
    counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
    rng=random.Random(126)
    vectors=[(0,0,1),(1,0,1),(0,1,-1),(0,4096,1),(4096,0,-1),
             (MIN,MAX,MAX),(MAX,MIN,MIN),(MIN,MAX,MAX-1),
             (MAX,MIN,MIN+1),(MIN,MIN+2,1),(MAX,MAX-2,-1),
             (MAX-1,MAX,MAX),(MIN+1,MIN,MIN)]
    vectors += [(rng.randint(-80,80),rng.randint(-80,80),rng.choice([i for i in range(-10,11) if i])) for _ in range(300)]
    # Native values must fit i128; every generated range here has <=4096 items.
    derived=[]
    for i,(start,stop,step) in enumerate(vectors):
        derived.append(f'print("R",{i})\nfor v in T(range({start},{stop},{step}), disable=True):\n    print(v)\n')
    for i in range(300):
        values=[rng.choice([MIN,MAX,rng.randint(-10**30,10**30)]) for _ in range(rng.randrange(0,21))]
        if i%2==0: literal=repr(values)
        else: literal=repr(tuple(values))
        derived.append(f'print("D",{i})\nfor v in Q.tqdm({literal}, disable=True):\n    print(v)\n')
    fixtures=[PREFIX+'''def seen(v: int)->int:
    print('seen',v)
    return v
for x in T(range(seen(4),seen(-2),seen(-2)),disable=True):
    print(x)
for v in Q.tqdm([seen(5),seen(6),seen(7)],disable=True):
    print(v)
    break
for x in T((seen(1),seen(2),seen(3)),disable=True):
    if x == 2:
        continue
    for y in T(range(2),disable=True):
        print(x,y)
for x in T(range(seen(0)),disable=True):
    print(999)
for x in T(range(seen(1),seen(3)),disable=True):
    print(x)
print(x)
''',*[PREFIX+''.join(derived[k:k+40]) for k in range(0,len(derived),40)],PREFIX+'for v in T('+repr([1]*4096)+',disable=True):\n    print(v)\n',PREFIX+'''if False:
    for x in T(range(5000),disable=True):
        print(x)
    for y in T(range(0,3,0),disable=True):
        print(y)
print(7)
''',PREFIX+'''def loop(n: int)->int:
    result=0
    for x in T(range(n),disable=True):
        result += x
        if x == 4:
            break
    return result
print(loop(0),loop(2),loop(10))
''']
    with tempfile.TemporaryDirectory(prefix='aor-tqdm-') as tmp:
        d=Path(tmp)
        def run(cmd,env=native):return sub.run(list(map(str,cmd)),cwd=d,env=env,stdin=sub.DEVNULL,capture_output=True,timeout=180)
        def binaries(source):
            path=d/'fixture.py';path.write_text(source);rs=d/'native.rs'
            conv=run([sys.executable,converter,path,'-o',rs]);assert conv.returncode==0,conv.stderr
            result=[]
            for mode in ('debug','opt'):
                exe=d/mode;c=run([rustc,'--edition=2021',*([] if mode=='debug' else ['-O']),rs,'-o',exe],build);assert c.returncode==0,c.stderr;result.append(exe)
            return path,result
        for source in fixtures:
            path,exes=binaries(source);ref=run([sys.executable,'-S',path],oracle);assert ref.returncode==0 and not ref.stderr,ref.stderr
            path.unlink()
            for exe in exes:
                got=run([exe]);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(got.stderr,got.stdout[-300:],ref.stdout[-300:]);counts['runs']+=1;counts['stdout']+=len(got.stdout)
        runtime=[('range(4097)',b'limits iterable length to 4096'),('range(10,-5000,-1)',b'limits iterable length to 4096'),(f'range({MIN},{MAX})',b'limits iterable length to 4096'),('range(1,2,0)',b'ValueError: range() arg 3 must not be zero')]
        for expression,token in runtime:
            path,exes=binaries(PREFIX+'for x in T('+expression+',disable=True):\n    print(999)\n')
            for exe in exes:
                got=run([exe]);assert got.returncode!=0 and not got.stdout and token in got.stderr and b'fixture.py:3:' in got.stderr,got.stderr;counts['runtime']+=1
        path,exes=binaries(PREFIX+'for x in T([1,2],disable=True):\n    print(x)\n')
        for exe in exes:
            for flag in ('TQDM_DISABLE','TQDM_MININTERVAL','TQDM_TOTAL'):
                got=run([exe],{**native,flag:'0'});assert got.returncode!=0 and not got.stdout and b'no TQDM_ environment overrides' in got.stderr,got.stderr;counts['runtime']+=1
            got=run([exe],{**native,'UNRELATED_TQDM_DISABLE':'1'});assert got.returncode==0 and got.stdout==b'1\n2\n' and not got.stderr;counts['runs']+=1;counts['stdout']+=len(got.stdout)
        invalid=[
            'for x in T([1]):\n    pass','for x in T([1],disable=False):\n    pass','for x in T([1],disable=1):\n    pass','flag=True\nfor x in T([1],disable=flag):\n    pass',
            'for x in T([1],disable=None):\n    pass','for x in T([1],disable=True,total=1):\n    pass','for x in T([1],disable=True,desc="x"):\n    pass','for x in T(iterable=[1],disable=True):\n    pass',
            'for x in T(*[[1]],disable=True):\n    pass','for x in T([1],**{"disable":True}):\n    pass','for x in T([True],disable=True):\n    pass','for x in T([1.0],disable=True):\n    pass','for x in T(["x"],disable=True):\n    pass',
            'for x in T([*[]],disable=True):\n    pass','for x in T({1,2},disable=True):\n    pass','for x in T("x",disable=True):\n    pass','for x in T(b"x",disable=True):\n    pass','for x in T([1 for i in range(2)],disable=True):\n    pass',
            'a=[1,2]\nfor x in T(a,disable=True):\n    pass','for x in T(range(),disable=True):\n    pass','for x in T(range(1,2,3,4),disable=True):\n    pass','for x in T(range(stop=2),disable=True):\n    pass','for x in T(range(True),disable=True):\n    pass','for x in T(range(*[2]),disable=True):\n    pass',
            'for x in T([1],disable=True):\n    pass\nelse:\n    pass','for a,b in T([1],disable=True):\n    pass','obj=T([1],disable=True)','print(T([1],disable=True))','T([1],disable=True)','T([1],disable=True).close()',
            'from tqdm import trange','from tqdm import *','from tqdm.auto import tqdm','import tqdm as print','from tqdm import tqdm as __annotations__',
            'for x in T([open("MUST_NOT_EXIST","w")],disable=True):\n    pass','for x in T('+repr([0]*4097)+',disable=True):\n    pass',
            'range=3\nfor x in T(range(2),disable=True):\n    pass','def range(n: int)->int:\n    return n\nfor x in T(range(2),disable=True):\n    pass','__builtins__=1\nfor x in T(range(2),disable=True):\n    pass',
        ]
        for src in invalid:
            path=d/'bad.py';path.write_text(PREFIX+src+'\n');rs=d/'protected.rs';prior=b'// unchanged';
            for form in ('stdout','new','existing'):
                rs.unlink(missing_ok=True)
                if form=='existing':rs.write_bytes(prior)
                got=run([sys.executable,converter,path,*(() if form=='stdout' else ('-o',rs))]);assert got.returncode!=0 and not got.stdout and b'bad.py:' in got.stderr,(src[:100],form,got.stderr)
                if form=='existing':assert rs.read_bytes()==prior
                else: assert not rs.exists()
                assert not (d/'MUST_NOT_EXIST').exists();counts['atomic']+=1
        path=d/'lazy.py';path.write_text('print(1)\n');a=run([sys.executable,converter,path]);
        for imp in ('import tqdm','from tqdm import tqdm','import tqdm as Q'):
            path.write_text(imp+'\nprint(1)\n');b=run([sys.executable,converter,path]);assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_tqdm' not in b.stdout;counts['unused']+=1
    print('PASS',counts,'actual CPython byte parity for',len(vectors)+300,'random/boundary iterables; no progress stdout/stderr')

if __name__=='__main__':main()
