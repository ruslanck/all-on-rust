#!/usr/bin/env python3
"""Compare bounded packaging 26.4 PEP440 versions with native Rust."""
import argparse
import importlib.metadata as meta
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import random

HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--converter', type=Path, default=HERE.parent/'py2rust.py')
parser.add_argument('--rustc', default='rustc')
args=parser.parse_args()
converter=args.converter.resolve()
assert sys.version_info[:3]==(3,12,16)
assert meta.version('packaging')=='26.4'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
def ok(p):
    assert p.returncode==0,(p.returncode,p.stdout,p.stderr)
    return p

decl='from packaging.version import Version as V\n'
versions=['0','1','1.0','1.0.0','1.2.3','1.2.3.4','1!1','0!001.00002','2!0','V01.02',' \x1cV1.01\x1f\r\n',
          '1.dev','1-dev-001','1a','1-alpha_02','1b0','1beta','1rc1','1preview-2','1pre','1c','1.0a1.dev1',
          '1.0.post','1-2','1_rev2','1r3','1.0.post1.dev2','1a1.post1.dev1','1.0+ABC-02_X','1+a','1+0',
          '1+1','1+a.1','1+a.b','1+001.0','1+foo.18446744073709551615','18446744073709551615!18446744073709551615.9',
          '0'*1023+'1','1.'+'0'*1022,'1.2.0.0.0','1.0.0+abc','1.0.0a1','1.0.0.dev1']
props='v,v.public,v.base_version,v.epoch,v.major,v.minor,v.micro,v.is_prerelease,v.is_postrelease,v.is_devrelease'
fixtures=[decl+''.join(f'v=V({x!r})\nprint({props})\n' for x in versions)]
rng=random.Random(4340)
pairs=[(x,x) for x in versions]+[(x,y) for x,y in zip(versions,versions[1:])]+[tuple(rng.sample(versions,2)) for _ in range(70)]
fixtures += [decl+''.join(f'a=V({x!r}); b=V({y!r}); print(a==b,a!=b,a<b,a<=b,a>b,a>=b)\n' for x,y in pairs)]
fixtures += [decl+"""def visit(s: str) -> str:
    print('visit',s)
    return s
a=V(visit('1.0'))
b=V(version=visit('1.0a1'))
print(a,b,bool(a),not b,str(a),f"b={b}")
print(V(visit('0')) < V(visit('1')) < V(visit('2')))
print(V(visit('2')) < V(visit('1')) < V(visit('0')))
print(False and bool(V('bad')), True or bool(V('bad')))
old=a
a=b
print(old,a,old>a)
""",
    'import packaging.version\nprint(packaging.version.Version("1.0"))\n',
    'import packaging.version as P\nprint(P.Version("1a"))\n',
    'from packaging import version as P\nprint(P.Version("1r"))\n',
]
bad=[decl+x+'\n' for x in (
    'V()','V(4)','V(x="1")','V("1","2")','V(*["1"])','V("1",version="2")',
    'V("1").release','V("1").local','V("1").pre','V("1").post','V("1").dev',
    'repr(V("1"))','hash(V("1"))','V("1") is V("1")','V("1")==1','V("1") < "2"',
    'v=V("1");v.major=2','v=V("1");del v.major','V("1").unknown()','V("1")[0]',
    'from packaging.version import parse','from packaging.version import *','V(open("MUST_NOT_EXIST","w"))')]
failures=[(decl+f'print(V({v!r}))\n','Invalid version: '+repr(v)) for v in (
    '', 'abc','1..2','1+','1_2','1+foo..bar','1.0-final','1.0a1a1','1\x00','1"\'bad',
    '1.0\n2','1.0.dev-post','!1')]
failures += [(decl+f'print(V({v!r}))\n','packaging.version.Version subset') for v in
    ('é1','0'*1024+'1','18446744073709551616','1+18446744073709551616')]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='packaging-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import packaging.version,importlib.metadata as m; assert m.version("packaging")=="26.4"'],root))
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
        if message.startswith('Invalid version:'):
            assert want.returncode and message.encode() in want.stderr and not want.stdout
        rs=cwd/'code.rs';ok(run([sys.executable,converter,py,'-o',rs],cwd));py.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));got=run([exe],cwd,native)
            assert got.returncode and message.encode() in got.stderr and b'fixture.py:2:' in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import packaging.version\nprint(7)\n',decl+'print(7)\n','print(7)\n')):
        cwd,py=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,py],cwd));assert b'mod py_packaging {' not in got.stdout
        counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks")
