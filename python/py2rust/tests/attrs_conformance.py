#!/usr/bin/env python3
"""Differential native record checks against installed attrs 26.1.0; no package installation."""
import argparse
import importlib.metadata
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PARSER = argparse.ArgumentParser(description=__doc__)
PARSER.add_argument('--converter', type=Path, default=HERE.parent/'py2rust.py')
PARSER.add_argument('--rustc', default='rustc')
OPTS = PARSER.parse_args()
CONVERTER = OPTS.converter.resolve()
assert importlib.metadata.version('attrs') == '26.1.0', 'reference requires already-installed attrs 26.1.0'
assert sys.version_info[:3] == (3, 12, 16), 'reference CPython 3.12.16'
ENV = {key: value for key, value in os.environ.items() if key not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONOPTIMIZE')}
ENV.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf8', LC_ALL='C')
NATIVE = ENV | {'PATH': ''}

def run(cmd, pwd, env=ENV):
    return subprocess.run([str(x) for x in cmd], cwd=pwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)

def ok(p):
    assert p.returncode == 0, (p.returncode, p.stdout, p.stderr)
    return p

I = 'from attrs import define as D, field as F\n'
DECL = I + '@D\nclass Pair:\n    x: int = F()\n    y: int\n'
fixtures = [
    DECL + 'p=Pair(0, -1)\nq=p\nprint(p, str(q), p.x, q.y, p==q, p!=Pair(0,0), bool(p), not p)\np=Pair(3, 2)\nprint(q,p,p==q,(q and p).x,(p or q).y)\n',
    '''import attrs
from attrs import define as B, field as C
from dataclasses import dataclass
import operator as op
@attrs.define()
class Alpha:
    z: int
    a: int = C()
@B
class Beta:
    z: int = attrs.field()
    a: int
@dataclass
class Gamma:
    z: int
    a: int
x=Alpha(3, -9)
y=Beta(3,-9)
g=Gamma(3,-9)
print(x,y,g,x==y,y==x,g==x,x==g,op.eq(x,Alpha(3,-9)),op.ne(x,g),op.truth(y))
print(f"x={x}",len(str(x)), (x and Alpha(7,8)).a)
''',
    '''from attrs import define as D
from attrs import field as F
@D()
class Elem:
    x: int = F()
    y: int
@D
class Tag:
    "docstring"
    val: int

def visit(n: int) -> int:
    print("visit", n)
    return n

def score(n: int) -> int:
    f = Elem(visit(n), visit(-n))
    return f.x * 2 + f.y
print(Elem(visit(1),visit(2)).y, bool(Tag(visit(3))))
print(Tag(visit(4))==Elem(visit(5),visit(6)))
print(Tag(visit(7))==Tag(visit(7))==Tag(visit(8)))
print(score(9), True or bool(Tag(1//0)), False and bool(Elem(1,1//0)))
''',
    DECL + 'print(Pair(-170141183460469231731687303715884105728,170141183460469231731687303715884105727))\n',
    'import attrs as a\n@a.define\nclass Wide:\n' + ''.join(f'    x{i}: int'+(' = a.field()' if i%2 else '')+'\n' for i in range(64)) + 'p=Wide('+','.join(str(i-32) for i in range(64))+')\nprint(p,p.x63,p.x0, bool(p))\n',
]
rng = random.Random(2610)
# Many exact structured outputs including equal and unequal records, both signed extrema.
vals = [0,1,-1, -(2**127), 2**127-1] + [rng.randrange(-(2**127),2**127) for _ in range(53)]
fixtures.append(DECL + '\n'.join(f'print(Pair({x}, {y}), Pair({x}, {y}) == Pair({x},{y}), Pair({x},{y}) != Pair({y},{x}))' for x,y in zip(vals, reversed(vals)))+'\n')
# Atomic rejections: same names/arguments remain deliberately outside subset.
bad = []
for src in ('p=Pair()', 'p=Pair(1)', 'p=Pair(1,2,3)', 'p=Pair(1,True)', 'p=Pair(1,2.0)', "p=Pair(1,'x')", 'p=Pair(x=1,y=2)', 'p=Pair(*[1,2])', 'print(Pair(3,4).no)', 'print(Pair.x)', 'print(Pair)', 'print(repr(Pair(1,2)))', 'print(Pair(1,2) is Pair(1,2))', 'print(Pair(1,2)<Pair(2,1))', 'print(Pair(1,2)==3)', 'p=Pair(1,2)\np.x=0', 'p=Pair(1,2)\np.x+=1', 'p=Pair(1,2)\ndel p.x', 'p=Pair(1,2)\nprint(p.__attrs_attrs__)', 'p=Pair(1,2)\nprint(p.__slots__)', 'p=Pair(1,2)\nprint(p.__dict__)', 'p=Pair(1,2)\nprint(p[0])', 'print(hash(Pair(1,2)))', 'D(Pair)', 'F()', 'x=F', 'x=D'):
    bad.append((DECL+src+'\n', None))
for body in ('x: int = 0', 'x: int = F(default=0)', 'x: int = F(factory=int)', 'x: int = F(0)', 'x: int = F(converter=int)', 'x: int = F(validator=int)', 'x: int = F(init=False)', 'x: int = F(repr=False)', 'x: int = F(eq=False)', 'x: int = F(kw_only=True)', 'x: int = F(alias="y")', 'x: int = F(*[])', 'x: int = F(**{})', 'x: int = other()', 'x = F()', 'x: float', 'x: "int"', '_x: int', 'int: int', 'self: int', 'mro: int', 'F: int', 'D: int', 'x: int\n    x: int', 'x: int\n    def method(self): pass', 'pass', 'x: int = open("MUST_NOT_EXIST", "w")'):
    bad.append((I+'@D\nclass Pair:\n    '+body+'\n', None))
for decl in ('@D(slots=False)\nclass P: x: int', '@D(frozen=True)\nclass P: x: int', '@D(order=True)\nclass P: x: int', '@D(auto_attribs=False)\nclass P: x: int', '@D(*[])\nclass P: x: int', '@D(**{})\nclass P: x: int', '@D\n@D\nclass P: x: int','@D\nclass P(object): x: int','@D\nclass P(metaclass=type): x: int','@D\nclass _P: x: int','@D\nclass float: x: int','@D\nclass P: pass','print(0)\n@D\nclass P: x: int','if False:\n    @D\n    class P: x: int','@D\nclass P: x: int\n@D\nclass P: y: int', '@D\nclass P: x: int\nP=1', '@D\nclass P: x: int\nD=1','@D\nclass P:\n'+'\n'.join(f'    x{i}: int' for i in range(65))):
    bad.append((I+decl+'\n',None))
for imp in ('from attrs import asdict','from attrs import validators','from attrs import *','from attrs import frozen','from attrs import define as int','from attrs import define as __name__','from attrs import field as _F','import attr','import attrs as print','from attrs import field as ｉｆ'):
    bad.append((imp+'\n',None))
# Explicit runtime evaluation ordering: even if only x read, y construction must fail.
failures = [DECL+'print(Pair(1,1//0).x)\n', DECL+'print(bool(Pair(1,1//0)))\n', DECL+'print(Pair(1,2)!=Pair(1//0,2))\n']
counts={'figures':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='attrs-verify-') as tmp:
    root=Path(tmp)
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    for i,source in enumerate(fixtures):
        cwd,py=paths(i,source)
        wanted=ok(run([sys.executable,'-I',py],cwd)); assert not wanted.stderr
        rf=cwd/'code.rs';ok(run([sys.executable,CONVERTER,py,'-o',rf],cwd))
        py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            binary=cwd/mode;ok(run([OPTS.rustc,'--edition=2021',*flags,rf,'-o',binary],cwd))
            got=ok(run([binary],cwd,NATIVE));assert not got.stderr and got.stdout==wanted.stdout,(i,mode,got.stdout,wanted.stdout)
            counts['figures']+=1;counts['stdout']+=len(got.stdout)
    for i,(source,_) in enumerate(bad):
        cwd,py=paths('bad'+str(i),source)
        out=cwd/'code.rs';old=b'// exact prior file\n';out.write_bytes(old)
        rej=run([sys.executable,CONVERTER,py,'-o',out],cwd)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (cwd/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,source in enumerate(failures):
        cwd,py=paths('err'+str(i),source);want=run([sys.executable,'-I',py],cwd)
        assert want.returncode and b'ZeroDivisionError' in want.stderr and not want.stdout
        rs=cwd/'code.rs';ok(run([sys.executable,CONVERTER,py,'-o',rs],cwd));py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([OPTS.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=run([exe],cwd,NATIVE)
            assert got.returncode and b'division by zero' in got.stderr and b'fixture.py:6:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import attrs\nprint(7)\n','from attrs import define, field\nprint(7)\n','print(7)\n')):
        cwd,py=paths('unused'+str(i),source);got=ok(run([sys.executable,CONVERTER,py],cwd));assert b'IntRecord::new' not in got.stdout
        counts['unused']+=1
print(f"{counts['figures']} native record runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks")
