#!/usr/bin/env python3
"""Compare bounded Pydantic BaseModel.model_dump with pinned Python reference."""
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
assert meta.version('pydantic')=='2.13.4' and meta.version('pydantic-core')=='2.46.4'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
def ok(p):
    assert p.returncode==0,(p.returncode,p.stdout,p.stderr)
    return p

decl='from pydantic import BaseModel as B\nclass M(B):\n    x: int\n    s: str\n'
fixtures=[
    decl+"""def visit(n: int) -> int:
    print('number', n)
    return n
def word(s: str) -> str:
    print('word', s)
    return s
m=M(s=word("текст"),x=visit(-2))
old=m
d=m.model_dump()
print(d, m.x, old.s, d["x"], d["s"], str(d), len(d), bool(m), bool(d))
m=M(x=0,s="")
print(old.model_dump(),m.model_dump(),f"d={d}",d==old.model_dump(),d!=m.model_dump())
print(False and bool(M(x=1//0,s="").model_dump()))
""",
    '''import pydantic as p
from pydantic import BaseModel
class A(p.BaseModel):
    s: str
    x: int
class R(BaseModel):
    x: int
    s: str
class Different(BaseModel):
    x: str
    s: str
m=A(x=7,s="a").model_dump()
n=R(s="a",x=7).model_dump()
d=Different(s="a",x="7").model_dump()
print(m,n,m==n,m!=n,m==d,m!=d)
a=m
if True:
    m=n
print(a,m,m["x"],m["s"],a==m, (a and m)["s"])
''',
    decl+'print(M(x=-170141183460469231731687303715884105728,s="").model_dump(), M(x=170141183460469231731687303715884105727,s="max").model_dump())\n',
    'from pydantic import BaseModel\nclass Wide(BaseModel):\n'+''.join(f'    f{i}: '+('int' if i%2 else 'str')+'\n' for i in range(64))+'w=Wide('+','.join(f'f{i}='+ (str(i) if i%2 else repr(str(i))) for i in reversed(range(64)))+')\nprint(w.model_dump(),w.f63,w.f0)\n',
]
rng=random.Random(23164)
strings=["", "'" , '"', """both'" """, '\x00\x1f\n\r\t\\', '\u00a0\u2028\ud7ff\ue000\U0010ffff','😀汉字 Русский e\u0301']
strings += [''.join(chr(c) for c in [rng.randrange(0,0xd800),rng.randrange(0xe000,0x110000)]) for _ in range(70)]
fixtures.append(decl+'\n'.join(f'print(M(x={i},s={s!r}).model_dump())' for i,s in enumerate(strings))+'\n')
bad=[]
for stmt in ('M()', 'M(1,"a")', 'M(x="1",s="a")', 'M(x=True,s="a")','M(x=1,s=2)','M(x=1,s=True)',
             'M(x=1,s=None)','M(x=1,s="a",z=1)','M(x=1)','M(s="a")','M(x=1,x=2,s="a")','M(x=1,**{"s":"a"})',
             'M(x=1,s="a").model_dump(mode="json")','M(x=1,s="a").model_dump(exclude={"x"})',
             'M(x=1,s="a").model_dump(1)','M(x=1,s="a").model_dump_json()','M.model_validate({"x":1,"s":"a"})',
             'M(x=1,s="a").z','print(M(x=1,s="a"))','print(str(M(x=1,s="a")))','print(M(x=1,s="a")==M(x=1,s="a"))',
             'print(M(x=1,s="a") is M(x=1,s="a"))','m=M(x=1,s="a"); m.x=2','m=M(x=1,s="a"); del m.x',
             'm=M(x=1,s="a").model_dump(); m["x"]=2','m=M(x=1,s="a").model_dump(); del m["x"]',
             'm=M(x=1,s="a").model_dump(); m.get("x")','m=M(x=1,s="a").model_dump(); m.items()',
             'print(M(x=1,s="a").model_dump()["unknown"])','k="x"; print(M(x=1,s="a").model_dump()[k])',
             'for k in M(x=1,s="a").model_dump(): print(k)','print(M(x=1,s="a").model_dump() is M(x=1,s="a").model_dump())',
             'print(M(x=1,s="a").model_dump()==1)','print(M(x=1,s="a").model_dump()<M(x=1,s="a").model_dump())',
             '__annotations__=M(x=1,s="a").model_dump()','__builtins__=M(x=1,s="a")',
             'M(x=1,s=open("MUST_NOT_EXIST","w"))'):
    bad.append(decl+stmt+'\n')
for field in ('x: int = 0','x: float','x: bool','model_dump: int','model_thing: str','int: int','self: int','_x: int','B: int','x: int\n    x: str','x: int\n    def f(self): pass'):
    bad.append('from pydantic import BaseModel as B\nclass M(B):\n    '+field+'\n')
bad += ['from pydantic import Field\n','from pydantic import BaseModel as print\n','import pydantic as _p\n',
        'from pydantic import BaseModel\nclass C(BaseModel): pass\n',
        'from pydantic import BaseModel\nclass C(BaseModel, frozen=True): x: int\n',
        'from pydantic import BaseModel\nclass C(BaseModel):\n'+''.join(f'    f{i}: int\n' for i in range(65))]
failures=[decl+'print(M(x=1//0,s="x").model_dump())\n',
          decl+'print(bool(M(s="x",x=1//0)))\n',decl+'print(M(x=1//0,s="x").s)\n']
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='pydantic-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import pydantic,importlib.metadata as m; assert m.version("pydantic")=="2.13.4" and m.version("pydantic-core")=="2.46.4"'],root))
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
        cwd,py=paths('bad'+str(i),source);out=cwd/'code.rs';old=b'// prior file\n';out.write_bytes(old)
        rej=run([sys.executable,converter,py,'-o',out],cwd)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (cwd/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,source in enumerate(failures):
        cwd,py=paths('err'+str(i),source);want=run([sys.executable,py],cwd)
        assert want.returncode and b'ZeroDivisionError' in want.stderr and not want.stdout
        rs=cwd/'code.rs';ok(run([sys.executable,converter,py,'-o',rs],cwd));py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=run([exe],cwd,native)
            assert got.returncode and b'division by zero' in got.stderr and b'fixture.py:5:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import pydantic\nprint(7)\n','from pydantic import BaseModel\nprint(7)\n',decl+'print(7)\n')):
        cwd,py=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,py],cwd));assert b'mod py_pydantic {' not in got.stdout
        counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks")
