#!/usr/bin/env python3
"""Differential native cattrs mapping tests against pinned cattrs 26.2.1; no installation."""
import argparse
import hashlib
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
PARSER.add_argument('--reference-wheel', type=Path, help='optional preexisting, verified cattrs26.2.1 wheel')
OPTS = PARSER.parse_args()
CONVERTER = OPTS.converter.resolve()
assert sys.version_info[:3] == (3, 12, 16), 'reference CPython 3.12.16'
ENV = {key: value for key, value in os.environ.items() if key not in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONOPTIMIZE')}
ENV.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf8', LC_ALL='C')
NATIVE = ENV | {'PATH': ''}
ORACLE = ENV.copy()
wheel_name = 'cattrs-26.2.1-py3-none-any.whl'
# Accept the pinned reference wheel if explicitly named or provided through
# PYTHONPATH. Do not retain arbitrary PYTHONPATH contents for subprocesses.
wheel = OPTS.reference_wheel
if wheel is None:
    wheel = next((Path(p) for p in os.environ.get('PYTHONPATH', '').split(os.pathsep)
                  if Path(p).name == wheel_name), None)
if wheel is not None:
    wheel = wheel.resolve()
    assert wheel.name == wheel_name and wheel.is_file()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == 'a12aaa3453dc8f633a815293179f08b7421ed18d2575c459c3c736f840beac24', 'reference wheel hash mismatch'
    ORACLE['PYTHONPATH'] = str(wheel)

def run(cmd, pwd, env=ENV):
    return subprocess.run([str(x) for x in cmd], cwd=pwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)

def ok(p):
    assert p.returncode == 0, (p.returncode, p.stdout, p.stderr)
    return p

I = 'from attrs import define as D, field as F\nfrom cattrs import unstructure as U\n'
DECL = I + '@D\nclass Pair:\n    x: int = F()\n    y: int\n'
fixtures = [
    DECL + 'p=Pair(0, -1)\nm=U(p)\nq=m\nprint(m, str(q), m["x"], q["y"], len(m), m==q, m!=U(Pair(0,0)), bool(m), not m)\np=Pair(3, 2)\nm=U(p)\nprint(q,m,m==q,(q and m)["x"],(m or q)["y"])\n',
    '''import attrs
import cattrs as C
from cattrs import unstructure as U
import operator as op
@attrs.define()
class Alpha:
    z: int
    a: int = attrs.field()
@attrs.define
class Beta:
    a: int = attrs.field()
    z: int
@attrs.define
class Gamma:
    z: int
    a: int
@attrs.define
class Tag:
    val: int
x=C.unstructure(Alpha(3, -9))
y=U(Beta(-9,3))
g=U(Gamma(3,-9))
t=U(Tag(3))
print(x,y,g,t,x==y,y==x,g==x,x==g,x!=t,op.eq(x,y),op.ne(x,t),op.truth(y))
print(f"x={x}",len(str(x)), (x and U(Alpha(7,8)))["a"])
a=x
if True:
    x=y
else:
    x=g
print(x,a,x["z"],x["a"],x==a)
''',
    '''from attrs import define as D, field as F
from cattrs import unstructure as U
@D()
class Elem:
    x: int = F()
    y: int
@D
class Tag:
    val: int

def visit(n: int) -> int:
    print("visit", n)
    return n

def score(n: int) -> int:
    f = U(Elem(visit(n), visit(-n)))
    return f["x"] * 2 + f["y"]
print(U(Elem(visit(1),visit(2)))["y"], bool(U(Tag(visit(3)))))
print(U(Tag(visit(4)))==U(Elem(visit(5),visit(6))))
print(U(Tag(visit(7)))==U(Tag(visit(7)))==U(Tag(visit(8))))
print(score(9), True or bool(U(Tag(1//0))), False and bool(U(Elem(1,1//0))))
''',
    DECL + 'print(U(Pair(-170141183460469231731687303715884105728,170141183460469231731687303715884105727)))\n',
    I+'@D\nclass Wide:\n'+''.join(f'    x{i}: int'+(' = F()' if i%2 else '')+'\n' for i in range(64))+'m=U(Wide('+','.join(str(i-32) for i in range(64))+'))\nprint(m,m["x63"],m["x0"],len(m),bool(m))\n',
]
rng = random.Random(2621)
vals = [0,1,-1, -(2**127), 2**127-1] + [rng.randrange(-(2**127),2**127) for _ in range(53)]
fixtures.append(DECL + '\n'.join(f'print(U(Pair({x}, {y})), U(Pair({x}, {y})) == U(Pair({x},{y})), U(Pair({x},{y})) != U(Pair({y},{x})))' for x,y in zip(vals, reversed(vals)))+'\n')
bad = []
for src in ('U()', 'U(Pair(1,2),Pair)', 'U(Pair(1,2),unstructure_as=Pair)', 'U(obj=Pair(1,2))', 'U(*[Pair(1,2)])', 'U(Pair(1,2),**{})','U(1)', 'U(True)', 'U(None)', 'U([1,2])', "U('x')", 'U(1.0)', 'U(Pair)', 'U(U(Pair(1,2)))', 'print(U)', 'x=U', 'print(U(Pair(1,2))["z"])', 'k="x"\nprint(U(Pair(1,2))[k])', 'print(U(Pair(1,2))[0])', 'print(U(Pair(1,2))[:])', 'print(U(Pair(1,2)).x)', 'print(U(Pair(1,2)).get("x"))', 'print(U(Pair(1,2)).keys())', 'print(U(Pair(1,2)).values())', 'print(U(Pair(1,2)).items())', 'm=U(Pair(1,2))\nm["x"]=0', 'm=U(Pair(1,2))\nm["x"]+=1', 'm=U(Pair(1,2))\ndel m["x"]', 'm=U(Pair(1,2))\nm.clear()', 'print(U(Pair(1,2)) is U(Pair(1,2)))', 'print(U(Pair(1,2))<U(Pair(2,1)))', 'print(U(Pair(1,2))==3)', 'print(U(Pair(1,2))==Pair(1,2))', 'print(repr(U(Pair(1,2))))', 'print(hash(U(Pair(1,2))))', 'for k in U(Pair(1,2)):\n    print(k)', 'print("x" in U(Pair(1,2)))', 'print(U(Pair(1,2)).__class__)', '__annotations__=U(Pair(1,2))', '__builtins__=U(Pair(1,2))', '__name__=U(Pair(1,2))', '__warningregistry__=U(Pair(1,2))', 'm=U(Pair(1,2))\nm=3', 'U(Pair(1,2), unstructure_as=open("MUST_NOT_EXIST", "w"))'):
    bad.append(DECL+src+'\n')
bad += [I+'from dataclasses import dataclass\n@dataclass\nclass Other: x: int\nprint(U(Other(1)))\n', I+'from types import SimpleNamespace\nprint(U(SimpleNamespace(x=1)))\n', DECL+'@D\nclass Other: z: int\nm=U(Pair(1,2))\nm=U(Other(1))\n']
for imp in ('from cattrs import Converter','from cattrs import GenConverter','from cattrs import structure','from cattrs import *','from cattrs import unstructure as int','from cattrs import unstructure as __name__','import cattrs as print','from cattrs import unstructure as ｉｆ','from cattrs import unstructure as _U','import cattrs.gen'):
    bad.append(imp+'\n')
failures = [DECL+'print(U(Pair(1,1//0))["x"])\n', DECL+'print(bool(U(Pair(1,1//0))))\n', DECL+'print(U(Pair(1,2))!=U(Pair(1//0,2)))\n', DECL+'print(len(U(Pair(1,1//0))))\n']
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='cattrs-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import importlib.metadata as m; assert m.version("attrs")=="26.1.0" and m.version("cattrs")=="26.2.1" and m.version("typing_extensions")=="4.16.0"; import cattrs'],root,ORACLE))
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    for i,source in enumerate(fixtures):
        cwd,py=paths(i,source)
        wanted=ok(run([sys.executable,py],cwd,ORACLE)); assert not wanted.stderr
        rf=cwd/'code.rs';ok(run([sys.executable,CONVERTER,py,'-o',rf],cwd))
        py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            binary=cwd/mode;ok(run([OPTS.rustc,'--edition=2021',*flags,rf,'-o',binary],cwd))
            got=ok(run([binary],cwd,NATIVE));assert not got.stderr and got.stdout==wanted.stdout,(i,mode,got.stdout,wanted.stdout)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        cwd,py=paths('bad'+str(i),source)
        out=cwd/'code.rs';old=b'// exact prior file\n';out.write_bytes(old)
        rej=run([sys.executable,CONVERTER,py,'-o',out],cwd)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (cwd/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,source in enumerate(failures):
        cwd,py=paths('err'+str(i),source);want=run([sys.executable,py],cwd,ORACLE)
        assert want.returncode and b'ZeroDivisionError' in want.stderr and not want.stdout
        rs=cwd/'code.rs';ok(run([sys.executable,CONVERTER,py,'-o',rs],cwd));py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([OPTS.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=run([exe],cwd,NATIVE)
            assert got.returncode and b'division by zero' in got.stderr and b'fixture.py:7:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import cattrs\nprint(7)\n','from cattrs import unstructure\nprint(7)\n','print(7)\n')):
        cwd,py=paths('unused'+str(i),source);got=ok(run([sys.executable,CONVERTER,py],cwd));assert b'mod py_cattrs {' not in got.stdout
        counts['unused']+=1
print(f"{counts['runs']} native mapping runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks")
