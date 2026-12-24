#!/usr/bin/env python3
"""Compare bounded SortedList against verified sortedcontainers 2.4.0."""
import argparse, hashlib, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference-wheel',required=True,type=Path)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='a163dcaede0f1c021485e957a39245190e74249897e2ae4b2aa38595db237ee0'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
ref=env|{'PYTHONPATH':str(wheel)};native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='from sortedcontainers import SortedList as S\n'
fixtures=[prefix+'''import sortedcontainers as M
def val(n: int) -> int:
    print("value",n)
    return n
s=S([val(5),val(1),val(1)])
b=s
print(s,len(s),bool(s))
b.add(value=val(3))
print(s,s[-1],b.bisect_left(value=3))
print(s,s.add(2))
s=M.SortedList(iterable=(8,7))
print(s,b,S((3,4)).bisect_left(4))
c=S()
print(c,len(c),bool(c),c.bisect_left(0))
for i in range(5):
    c.add(4-i)
print(c,c[-5],c.bisect_left(3),str(c))
print(f"value: {c}")
''',prefix+'''s=S()
for i in range(4096):
    s.add((4095-i)//2)
print(len(s),s[0],s[-1],s.bisect_left(1234),s.bisect_left(4096))
for j in range(2048):
    print(s.bisect_left(j),s[j],s[-j-1])
''',prefix+'''lo=-170141183460469231731687303715884105728
hi=170141183460469231731687303715884105727
s=S((hi,lo,0,hi,lo))
print(s,s.bisect_left(lo),s.bisect_left(hi),s.bisect_left(-1),s.bisect_left(1))
s.add(lo)
print(s[0],s[-1],s.bisect_left(0),len(s))
print(S().add(3),S((1,1,1)).bisect_left(1),S(iterable=[]))
''',prefix+f's=S([{",".join(str(i//2) for i in reversed(range(4096)))}])\nprint(len(s),s[0],s[-1],s.bisect_left(1234))\n']
# Reproducible, trusted synthetic programs. A count tracks generated operations.
rng=random.Random(100);steps=0
for start in ([],[1,2,1],list(range(-10,10)),[2**127-1,-2**127]):
    code=[prefix,f's=S({start!r})\n','alias=s\n'];size=len(start)
    for i in range(150):
        x=rng.choice([rng.randrange(-1000,1000),rng.randrange(-7,8),2**127-1,-2**127])
        r=rng.randrange(4)
        if r==0 or not size:
            code.append(f'alias.add({x})\n');size+=1
        elif r==1:
            code.append(f'print(s.bisect_left({x}),alias.bisect_left(value={x}))\n')
        elif r==2:
            index=rng.randrange(-size,size)
            code.append(f'print(s[{index}],alias[{index}])\n')
        else:
            code.append('print(len(s),bool(alias))\n')
        steps+=1
    code.append('print(s,alias)\n')
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'S(1)', 'S(True)', 'S(None)', 'S([1.0])', 'S((True,))', 'S(["1"])', 'S([1], key=None)',
    'S([1], [2])','S(iterable=None)','S(*[[1]])','S(**{"iterable":[1]})','x=[1];s=S(x)',
    's=S();s.add(True)','s=S();s.add("1")','s=S();s.bisect_left(1.0)','s=S();s.bisect_left()',
    's=S();s.add(1,2)','s=S();s.add(value=1,other=2)','s=S();s.add(*[1])','s=S();s.bisect_left(key=1)',
    's=S();s.clear()','s=S();s.remove(1)','s=S();print(s==s)','s=S();print(s is s)',
    's=S();print(1 in s)','s=S();print(s[True])','s=S();print(s[:1])','s=S();s[0]=1',
    's=S();del s[0]','s=S();\nfor v in s:\n    print(v)','from sortedcontainers import SortedDict',
    'from sortedcontainers import *','from sortedcontainers import SortedList as print',
    '__builtins__=S()','s=S();s.add(open("MUST_NOT_EXIST","w"))',
)]
bad.append(prefix+'S(['+','.join(['1']*4097)+'])\n')
errors=[(prefix+'s=S()\nprint(s[0])\n','IndexError: list index out of range',3,True),
        (prefix+'s=S([1,2])\nprint(s[-3])\n','IndexError: list index out of range',3,True),
        (prefix+'s=S([1])\nprint(s[170141183460469231731687303715884105727])\n','IndexError: list index out of range',3,True),
        (prefix+'s=S([1])\nprint(s[-170141183460469231731687303715884105728])\n','IndexError: list index out of range',3,True),
        (prefix+'s=S()\nfor i in range(4097):\n    s.add(i)\n','length exceeds subset limit 4096',4,False)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='sorted-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import sortedcontainers; assert sortedcontainers.__version__=="2.4.0"'],root,ref))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,path],d,ref));assert not want.stderr;path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native))
            assert (got.stdout,got.stderr)==(want.stdout,want.stderr),(i,mode,got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,path=paths('bad'+str(i),source);out=d/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rej=run([sys.executable,converter,path,'-o',out],d)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (d/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,(source,token,line,compare) in enumerate(errors):
        d,path,rs=translate('err'+str(i),source)
        if compare:
            want=run([sys.executable,path],d,ref);assert want.returncode and token.encode() in want.stderr and not want.stdout,want.stderr
        path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode and token.encode() in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import sortedcontainers\nprint(7)\n',prefix+'print(7)\n','print(7)\n')):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert b'mod py_sorted {' not in got.stdout;counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks; {steps} randomized operations")
