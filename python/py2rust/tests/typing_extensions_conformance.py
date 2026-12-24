#!/usr/bin/env python3
"""Compare bounded typing_extensions 4.16.0 descriptors with native Rust."""
import argparse
import importlib.metadata as meta
import os
from pathlib import Path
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
assert meta.version('typing-extensions')=='4.16.0'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
def ok(p):
    assert p.returncode==0,(p.returncode,p.stdout,p.stderr)
    return p

decl='from typing_extensions import get_origin as O, get_args as A\n'
fixtures=[
    decl+"""def visit(n: int) -> int:
    print('index', n)
    return n
o=O(tp=list[int])
a=A(list[int])
print(o,a,a[visit(0)],a[visit(-1)],len(a),bool(a),bool(o),not a,not o)
print(o is list,o == list,o is not int,o != int,a[0] is int, int is not list)
print(a==(int,),(int,)==a,a!=A(tp=list[int]),a==a)
print(str(o),str(a),f"o={o} a={a} item={a[-1]}")
old=o
o=a[0]
print(old,o,old is o, (old and o) is int, (o or old) is int)
b=a
a=(int,)
print(a,b,a==b,len(b))
print(False and bool(a[1//0]),True or bool(a[5]))
""",
    '''import typing_extensions as T
from typing_extensions import get_origin, get_args
import operator as op
def read(n: int) -> str:
    a=T.get_args(tp=list[int])
    return str(a[n])
a=get_args(list[int])
for n in range(-1,1):
    print(read(n),a[n] is int,op.eq(a,(int,)),op.ne(get_origin(list[int]),int),op.truth(a))
x=int
if True:
    x=T.get_origin(list[int])
print(x,(x if True else int)==list)
''',
    decl+"""print(O(list[int]) is list is O(list[int]))
print(O(list[int]) == int == A(list[int])[1//0])
print(A(list[int]) == (int,) == A(tp=list[int]))
""",
    'from typing_extensions import get_args\nprint(get_args(list[int]))\n',
    'import typing_extensions\nprint(typing_extensions.get_origin(list[int]))\n',
]
bad=[]
for stmt in ('O()', 'A()', 'O(list)', 'A(int)', 'O(list[str])','A(list[bool])','O(list[list[int]])',
             'A(tuple[int])','O(dict[str,int])','A(list[1])','A(list[int,])','O(list[int|str])','O(list[int],list[int])',
             'A(x=list[int])','O(list[int],tp=list[int])','A(*[list[int]])','O(**{"tp":list[int]})',
             'generic=list[int]; A(generic)','A(list[int])[True]','A(list[int])[1.0]','A(list[int])["x"]',
             'A(list[int])[:]','len(O(list[int]))','O(list[int])[0]','O(list[int]).__name__',
             'A(list[int]) is A(list[int])','A(list[int]) < A(list[int])','O(list[int]) < int',
             'O(list[int])==1','O(list[int])==A(list[int])','A(list[int])==(list,)','A(list[int])==1',
             'a=A(list[int]);a[0]=int','a=A(list[int]);del a[0]','a=A(list[int]);a.append(int)',
             'for item in A(list[int]): print(item)','hash(O(list[int]))','repr(A(list[int]))',
             'O(list[int])()','from typing_extensions import Annotated','from typing_extensions import *',
             'from typing_extensions import get_origin as print','from typing_extensions import get_args as list',
             '__annotations__=A(list[int])','__builtins__=O(list[int])',
             'list=1; O(list[int])','A(list[int]);list=1','__builtins__=1;O(list[int])',
             'O(list[int]);__builtins__=1','O(list[open("MUST_NOT_EXIST","w")])'):
    bad.append(decl+stmt+'\n')
bad += [
    decl+'def list(x: int) -> int:\n    return x\nprint(O(list[int]))\n',
    decl+'from dataclasses import dataclass\n@dataclass\nclass list: x: int\nprint(O(list[int]))\n',
    decl+'def f(list: int) -> str:\n    return str(O(list[int]))\nprint(f(1))\n',
    decl+'def f() -> str:\n    v=str(A(list[int]))\n    list=1\n    return v\nprint(f())\n',
    decl+'def f() -> str:\n    return str(A(list[int]))\nlist=1\nprint(f())\n',
    decl+'def f() -> str:\n    return str(A(list[int]))\nprint(f())\nlist=1\n',
    decl+'def f() -> str:\n    __builtins__=1\n    return str(O(list[int]))\nprint(f())\n',
    'import typing_extensions as _T\n',
    'import typing_extensions as int\n',
    'from typing_extensions import get_origin as ｉｆ\n',
    'import typing_extensions\nprint(typing_extensions.TypeVar("T"))\n',
    'from typing_extensions import get_args\nimport math as list\nprint(get_args(list[int]))\n',
    'from typing_extensions import get_args\nfrom typing_extensions import get_origin as int\nprint(get_args(list[int]))\n',
]
failures=[(decl+f'print(A(list[int])[{n}])\n',message) for n,message in [
    ('1','tuple index out of range'),('-2','tuple index out of range'),
    ('170141183460469231731687303715884105727',"cannot fit 'int' into an index-sized integer"),
    ('-170141183460469231731687303715884105728',"cannot fit 'int' into an index-sized integer"),
    ('1//0','division by zero')]]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='typingext-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import typing_extensions,importlib.metadata as m; assert m.version("typing-extensions")=="4.16.0"'],root))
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
    for i,(source,message) in enumerate(failures):
        cwd,py=paths('err'+str(i),source);want=run([sys.executable,py],cwd)
        reference_message='division' if message=='division by zero' else message
        assert want.returncode and reference_message.encode() in want.stderr and not want.stdout
        rs=cwd/'code.rs';ok(run([sys.executable,converter,py,'-o',rs],cwd));py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=run([exe],cwd,native)
            assert got.returncode and message.encode() in got.stderr and b'fixture.py:2:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import typing_extensions\nprint(7)\n',decl+'print(7)\n','print(7)\n')):
        cwd,py=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,py],cwd));assert b'mod py_typingext {' not in got.stdout
        counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks")
