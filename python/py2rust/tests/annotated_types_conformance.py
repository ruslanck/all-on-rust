#!/usr/bin/env python3
"""Compare bounded annotated_types Gt/MinLen with installed 0.8.0 reference."""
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
parser.add_argument('--converter', type=Path, default=HERE.parent/'py2rust.py')
parser.add_argument('--rustc', default='rustc')
args=parser.parse_args()
converter=args.converter.resolve()
assert sys.version_info[:3]==(3,12,16)
assert meta.version('annotated-types')=='0.8.0'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
def ok(p):
    assert p.returncode==0,(p.returncode,p.stdout,p.stderr)
    return p

decl='from annotated_types import Gt as G, MinLen as M\n'
fixtures=[
    decl+"""def visit(n: int) -> int:
    print("visit", n)
    return n
g=G(gt=visit(-4))
m=M(min_length=visit(-4))
print(g, m, g.gt, m.min_length, str(g), str(m), f"g={g} m={m}", bool(g), bool(m), not g, not m)
print(g==m, m==g, g!=m, m!=g, g==G(-4), m!=M(0))
old=g
g=G(0)
print(old,g, (old and g).gt, (g or old).gt, bool(g), bool(M(0)))
print(G(visit(1))==M(visit(2)))
print(G(visit(3))==G(visit(3))==G(visit(4)))
print(True or bool(G(1//0)), False and bool(M(1//0)))
""",
    '''import annotated_types as A
from annotated_types import Gt, MinLen as L
import operator as op
def read(n: int) -> int:
    x=A.Gt(gt=n)
    y=L(min_length=n-1)
    if n > 0:
        x=Gt(n*2)
    return x.gt+y.min_length
print(read(0),read(4))
g=A.Gt(-1)
for n in range(3):
    old=g
    g=Gt(n)
    print(g,old,(g if n>1 else old).gt, op.eq(g,old),op.ne(g,L(n)),op.truth(g))
''',
    decl+'print(G(-170141183460469231731687303715884105728), M(min_length=170141183460469231731687303715884105727))\nprint(M(-170141183460469231731687303715884105728).min_length,G(170141183460469231731687303715884105727).gt)\n',
]
rng=random.Random(92008)
vals=[-(2**127),2**127-1,-1,0,1]+[rng.randrange(-(2**127),2**127) for _ in range(67)]
fixtures.append(decl+'\n'.join(f'print(G(gt={x}), M(min_length={y}), G({x}).gt, M({y}).min_length, G({x})==G({y}), G({x})!=M({x}), M({x})==M({y}))' for x,y in zip(vals,reversed(vals)))+'\n')
bad=[]
for stmt in ('G()', 'M()', 'G(1,2)', 'M(1,2)', 'G(1,gt=2)', 'M(1,min_length=2)',
             'G(min_length=1)', 'M(gt=1)', 'G(**{"gt":1})','M(*[1])',
             'G(True)','M(False)','G("1")','M(1.0)','G(None)','M([1])',
             'G(170141183460469231731687303715884105728)',
             'M(-170141183460469231731687303715884105729)',
             'G(1).min_length','M(1).gt','G(1).other','G(1).__class__','G(1).gt()',
             'G(1)[0]','len(M(1))','G(1)==1','G(1)==None','G(1)<G(2)',
             'G(1) is G(1)','G(1) is not M(1)','hash(G(1))','repr(M(1))',
             'g=G(1); g.gt=2','m=M(1);del m.min_length','g=G(1);g=M(1)',
             'print(G(1)+G(2))','for n in G(1): print(n)',
             'from annotated_types import Ge','from annotated_types import MaxLen',
             'from annotated_types import Gt as print','from annotated_types import *',
             '__annotations__=G(1)','__builtins__=M(1)','__name__=G(1)',
             'G(open("MUST_NOT_EXIST","w"))'):
    bad.append(decl+stmt+'\n')
bad += ['import annotated_types as _A\n','import annotated_types as bool\n',
        'from annotated_types import Gt as ｉｆ\n',
        'import annotated_types\nprint(annotated_types.Lt(1))\n',
        'from annotated_types import Gt\nclass C(Gt): pass\n',
        'from annotated_types import Gt\nfrom typing import Annotated\nx: Annotated[int,Gt(1)]=2\n']
failures=[decl+'print(G(1//0).gt)\n',decl+'print(bool(M(min_length=1//0)))\n',decl+'print(G(1)==M(1//0))\n']
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='annotated-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import annotated_types, importlib.metadata as m; assert m.version("annotated-types")=="0.8.0"'],root))
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    for i,source in enumerate(fixtures):
        cwd,py=paths(i,source);want=ok(run([sys.executable,py],cwd));assert not want.stderr
        rs=cwd/'code.rs';ok(run([sys.executable,converter,py,'-o',rs],cwd));py.unlink()
        for mode, flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=ok(run([exe],cwd,native))
            assert (got.stdout,got.stderr)==(want.stdout,want.stderr),(i,mode,got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        cwd,py=paths('bad'+str(i),source);out=cwd/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rej=run([sys.executable,converter,py,'-o',out],cwd)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (cwd/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,source in enumerate(failures):
        cwd,py=paths('err'+str(i),source);want=run([sys.executable,py],cwd)
        assert want.returncode and b'ZeroDivisionError' in want.stderr and not want.stdout
        rs=cwd/'code.rs';ok(run([sys.executable,converter,py,'-o',rs],cwd));py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=run([exe],cwd,native)
            assert got.returncode and b'division by zero' in got.stderr and b'fixture.py:2:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import annotated_types\nprint(7)\n',decl+'print(7)\n','print(7)\n')):
        cwd,py=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,py],cwd));assert b'mod py_annotated {' not in got.stdout
        counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks")
