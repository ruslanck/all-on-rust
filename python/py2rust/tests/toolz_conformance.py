#!/usr/bin/env python3
"""Compare bounded direct partition_all loops against verified toolz 1.2.0."""
import argparse
import hashlib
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
parser.add_argument('--reference-wheel',required=True,type=Path)
args=parser.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='890f820b1cb8152785aaf9386d8707770110809035800985ca65cb24ce1120ef'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
ref=env|{'PYTHONPATH':str(wheel)}
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(p):
    assert not p.returncode,(p.returncode,p.stdout,p.stderr)
    return p
prefix='from toolz import partition_all as P\n'
fixtures=[prefix+'''import toolz as T

def val(x: int) -> int:
    print("seen",x)
    return x
n=2
for pre in P(1,[100]):
    previous=pre
for group in P(val(n),(val(1),val(2),val(3),val(4),val(5))):
    print(group,len(group),group[-1],bool(group),str(group),f"{group}")
    alias=group
    print(previous,group==alias,group!=previous)
    previous=group
    for item in group:
        print(item)
    if len(group)==1:
        continue
    for inner in T.partition_all(2,[8,9,10]):
        print(inner)
        break
print(group,previous)
for group in P(val(0),[val(3),val(4)]):
    print(999)
for group in P(val(-1),[val(3),val(4)]):
    print(999)
for group in P(1,()):
    print(999)
for group in P(-9223372036854775808,[1]):
    print(999)
print(group)
for group in P(4096,[1,2]):
    print(group)
for group in P(1,[1,2,3]):
    print(group)
    break
print(group)
''']
rng=random.Random(98);candidate=[]
for m in range(13):
    for n in range(-2,9):
        values=[rng.randrange(-(1<<63),1<<63) for _ in range(m)]
        seq=repr(values) if n%2==0 else repr(tuple(values))
        candidate.append(f'for group in P({n},{seq}):\n    print(group)\n')
for i in range(0,len(candidate),30):fixtures.append(prefix+''.join(candidate[i:i+30]))
fixtures.append(prefix+f'for group in P(4096,[{",".join(str(i) for i in range(4096))}]):\n    print(len(group),group[0],group[-1])\n')
fixtures.append(prefix+'''for group in P(1,[-170141183460469231731687303715884105728,170141183460469231731687303715884105727]):
    print(group)
''')
bad=[prefix+x+'\n' for x in (
 'P(1,[1])','g=P(1,[1])','print(P(1,[1]))','for g in P(1):\n    print(g)',
 'for g in P():\n    print(g)','for g in P(1,[1],False):\n    print(g)',
 'for g in P(1,seq=[1]):\n    print(g)','for g in P(n=1,seq=[1]):\n    print(g)',
 'for g in P(1,[True]):\n    print(g)','for g in P(1,[1.0]):\n    print(g)','for g in P(1,["x"]):\n    print(g)',
 'for g in P(True,[1]):\n    print(g)','for g in P(None,[1]):\n    print(g)',
 'for g in P(1.0,[1]):\n    print(g)','for g in P("1",[1]):\n    print(g)',
 's=[1];\nfor g in P(1,s):\n    print(g)','for g in P(1,range(10)):\n    print(g)',
 'for g in P(1,[*[1]]):\n    print(g)','for g in P(*(1,[1])):\n    print(g)',
 'for g in P(1,[open("MUST_NOT_EXIST","w")]):\n    print(g)',
 'for a,b in P(2,[1,2]):\n    print(a,b)','for g in P(1,[1]):\n    print(g)\nelse:\n    print(0)',
 'def f(P: int) -> int:\n    return 0','P=1',
 'from toolz import first','from toolz import *',
 'from toolz import partition_all as print','from toolz import partition_all as __builtins__',
 'for g in P(1,[1]):\n    g[0]=2','for g in P(1,[1]):\n    print(g[:1])',
 'for g in P(1,[1]):\n    print(g<g)','for g in P(1,[1]):\n    print(g is g)',
 'for g in P(1,[1]):\n    print(g == [1])','for g in P(1,[1]):\n    print(g[True])')]
bad.append(prefix+'for g in P(1,['+','.join(['1']*4097)+']):\n    print(g)\n')
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='toolz-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import toolz; assert toolz.__version__=="1.2.0"'],root,ref))
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    def compile_modes(n,source):
        d,p=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,p,'-o',rs],d));return d,p,rs
    for i,source in enumerate(fixtures):
        d,p,rs=compile_modes(i,source);want=ok(run([sys.executable,p],d,ref));assert not want.stderr;p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native));assert (got.stdout,got.stderr)==(want.stdout,want.stderr),(i,mode,got.stdout,want.stdout,got.stderr);counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,p=paths('bad'+str(i),source);out=d/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rej=run([sys.executable,converter,p,'-o',out],d)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (d/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    errors=[]
    for size,token,compare in ((4097,b'size exceeds subset limit 4096',False),(-(1<<127),b"OverflowError: cannot fit 'int' into an index-sized integer",True),((1<<127)-1,b"OverflowError: cannot fit 'int' into an index-sized integer",True)):
        source=prefix+f'''def val(x: int) -> int:
    print(x)
    return x
for g in P(val({size}),[val(17),val(18)]):
    print(g)
'''
        errors.append((source,token,compare,5,f'{size}\n17\n18\n'.encode()))
    for index,token in ((-2,b'IndexError: tuple index out of range'),(1,b'IndexError: tuple index out of range'),(-(1<<127),b"IndexError: cannot fit 'int' into an index-sized integer")):
        errors.append((prefix+f'for g in P(1,[1]):\n    print(g[{index}])\n',token,True,3,b''))
    for i,(source,token,compare,line,expected) in enumerate(errors):
        d,p,rs=compile_modes('err'+str(i),source)
        if compare:
            want=run([sys.executable,p],d,ref);assert want.returncode and token in want.stderr and want.stdout==expected,want.stderr
        p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native);assert got.returncode and token in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr and got.stdout==expected,got.stderr;counts['runtime']+=1
    for i,source in enumerate(('import toolz\nprint(7)\n',prefix+'print(7)\n','print(7)\n')):
        d,p=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,p],d));assert b'mod py_toolz {' not in got.stdout;counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks; {len(candidate)} size/length pairs")
