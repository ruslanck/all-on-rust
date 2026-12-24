#!/usr/bin/env python3
"""Compare bounded direct chunked loops against more-itertools 11.2.1."""
import argparse
import importlib.metadata as meta
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--converter',type=Path,default=HERE.parent/'py2rust.py')
parser.add_argument('--rustc',default='rustc')
args=parser.parse_args();converter=args.converter.resolve()
assert sys.version_info[:3]==(3,12,16)
assert meta.version('more-itertools')=='11.2.1'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(p):
    assert not p.returncode,(p.returncode,p.stdout,p.stderr)
    return p
prefix='from more_itertools import chunked as C\n'
fixtures=[prefix+'''import more_itertools as M
from heapq import heappush,heappop
from copy import copy

def val(x: int) -> int:
    print("seen",x)
    return x
n=2
previous=[100]
for group in C((val(1),val(2),val(3),val(4),val(5)),val(n)):
    print(group,len(group),group[-1],bool(group),str(group),f"{group}")
    print(previous)
    old=group
    snapshot=copy(group)
    heappush(old,-1)
    print(group,old,snapshot,group==old)
    print(heappop(group))
    previous=group
    if len(group)==1:
        continue
    for inner in M.chunked([8,9,10],2):
        print(inner)
        break
print(group,previous)
for group in C([val(3),val(4)],val(0)):
    print(999)
for group in C((),1):
    print(999)
print(group)
for group in C([1,2],4096):
    print(group)
for group in C([1,2,3],1):
    print(group)
    break
print(group)
''']
rng=random.Random(97);candidate=[]
for m in range(13):
    for n in range(9):
        values=[rng.randrange(-(1<<63),1<<63) for _ in range(m)]
        seq=repr(values) if n%2==0 else repr(tuple(values))
        candidate.append(f'for group in C({seq},{n}):\n    print(group)\n')
for i in range(0,len(candidate),30):fixtures.append(prefix+''.join(candidate[i:i+30]))
fixtures.append(prefix+f'for group in C([{",".join(str(i) for i in range(4096))}],4096):\n    print(len(group),group[0],group[-1])\n')
fixtures.append(prefix+'''for group in C([-170141183460469231731687303715884105728,170141183460469231731687303715884105727],1):
    print(group)
''')
bad=[prefix+x+'\n' for x in (
 'C([1],1)','g=C([1],1)','print(C([1],1))','for g in C([1]):\n    print(g)',
 'for g in C():\n    print(g)','for g in C([1],1,False):\n    print(g)',
 'for g in C([1],1,strict=False):\n    print(g)','for g in C([1],n=1):\n    print(g)',
 'for g in C(iterable=[1],n=1):\n    print(g)','for g in C([True],1):\n    print(g)',
 'for g in C([1.0],1):\n    print(g)','for g in C(["x"],1):\n    print(g)',
 'for g in C([1],True):\n    print(g)','for g in C([1],None):\n    print(g)',
 'for g in C([1],1.0):\n    print(g)','for g in C([1],"1"):\n    print(g)',
 's=[1];\nfor g in C(s,1):\n    print(g)','for g in C(range(10),1):\n    print(g)',
 'for g in C([*[1]],1):\n    print(g)','for g in C(*([1],1)):\n    print(g)',
 'for g in C([open("MUST_NOT_EXIST","w")],1):\n    print(g)',
 'for a,b in C([1,2],2):\n    print(a,b)','for g in C([1],1):\n    print(g)\nelse:\n    print(0)',
 'def f(C: int) -> int:\n    return 0','C=1',
 'from more_itertools import first','from more_itertools import *',
 'from more_itertools import chunked as print','from more_itertools import chunked as __builtins__')]
bad.append(prefix+'for g in C(['+','.join(['1']*4097)+'],1):\n    print(g)\n')
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='chunked-verify-') as tmp:
    root=Path(tmp)
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    def compile_modes(n,source):
        d,p=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,p,'-o',rs],d));return d,p,rs
    for i,source in enumerate(fixtures):
        d,p,rs=compile_modes(i,source);want=ok(run([sys.executable,p],d));assert not want.stderr;p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native));assert (got.stdout,got.stderr)==(want.stdout,want.stderr),(i,mode,got.stdout,want.stdout,got.stderr);counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,p=paths('bad'+str(i),source);out=d/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rej=run([sys.executable,converter,p,'-o',out],d)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (d/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,(size,token) in enumerate(((-1,b'ValueError: n must be at least 0'),(-(1<<127),b'ValueError: n must be at least 0'),(4097,b'size exceeds subset limit 4096'),((1<<127)-1,b'size exceeds subset limit 4096'))):
        source=prefix+f'''def val(x: int) -> int:
    print(x)
    return x
for g in C([val(17),val(18)],val({size})):
    print(g)
'''
        d,p,rs=compile_modes('err'+str(i),source)
        expected=f'17\n18\n{size}\n'.encode()
        if size<0:
            want=run([sys.executable,p],d);assert want.returncode and token in want.stderr and want.stdout==expected
        p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native);assert got.returncode and token in got.stderr and b'fixture.py:5:' in got.stderr and got.stdout==expected,got.stderr;counts['runtime']+=1
    for i,source in enumerate(('import more_itertools\nprint(7)\n',prefix+'print(7)\n','print(7)\n')):
        d,p=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,p],d));assert b'mod py_more_itertools {' not in got.stdout;counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks; {len(candidate)} size/length pairs")
