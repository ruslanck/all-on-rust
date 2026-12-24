#!/usr/bin/env python3
"""Compare a bounded Linux cache-path adapter against platformdirs 4.16.0."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--converter', type=Path, default=HERE.parent/'py2rust.py')
parser.add_argument('--rustc', default='rustc')
parser.add_argument('--reference-wheel', type=Path)
args = parser.parse_args()
converter = args.converter.resolve()
assert sys.version_info[:3] == (3,12,16) and sys.platform == 'linux'
# No inherited Python module lookup or arbitrary dependency installation.
env = {k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE','HOME','XDG_CACHE_HOME','ANDROID_DATA','ANDROID_ROOT','ANDROID_ARGUMENT')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C',PYTHONUTF8='1',HOME='/synthetic/nonexistent/home')
reference = env.copy()
if args.reference_wheel:
    wheel = args.reference_wheel.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == 'b1e850499b77dd0c1d949a34c72f54efa964c59e66eb94bcc9ea05ceeb33dc18'
    reference['PYTHONPATH'] = str(wheel)
native=env|{'PATH':''}

def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
def ok(p):
    assert not p.returncode,(p.returncode,p.stdout,p.stderr)
    return p

def changed_env(base,home,xdg):
    result=base.copy()
    for key,value in [('HOME',home),('XDG_CACHE_HOME',xdg)]:
        if value is None: result.pop(key,None)
        else: result[key]=value
    return result

decl='from platformdirs import user_cache_dir as U\n'
source='''import platformdirs
import platformdirs as P
from platformdirs import user_cache_dir as U
from platformdirs import user_cache_dir

def visit(s: str) -> str:
    print("visit", s)
    return s

result=U(visit("проект"))
print(result, len(result), bool(result))
print(P.user_cache_dir(appname="Project-2"))
print(platformdirs.user_cache_dir("_a.b"))
print(user_cache_dir(appname="a b"))
print(False and bool(U("/invalid")), True or bool(U("..")))
'''
source += ''.join(f'print(U({name!r}))\n' for name in ('😀', 'א', 'A'*255, 'é'*127+'x', 'абв', 'a:~!'))
conditions=[('/synthetic/home',None),('/synthetic/home',''),('/synthetic/home///',''),('/',None),('////',None),
            ('//synthetic//home///',None),('/synthetic/./home/..',''),('/synthetic/home','//cache///'),
            ('/synthetic/home','/cache'),('/synthetic/home','/'),('/дом','/кэш с пробелами/'),
            ('/'+'h'*4095,None),('/home','/'+'x'*4095)]
compile_rejects=[decl+s+'\n' for s in (
    'U()', 'U(None)', 'U(3)', 'U(True)', 'U(3.0)', 'U(b"a")','U([1])',
    'U("a","b")','U(foo="a")','U(*["a"])','U(**{"appname":"a"})','U("a",appname="b")',
    'U("a",ensure_exists=True)','U(appname="a",opinion=False)','U("a",appauthor="b")','U("a",version="1")',
    'U("a",use_site_for_root=True)','U(open("MUST_NOT_EXIST","w"))','from platformdirs import *',
    'from platformdirs import user_data_dir','from platformdirs import user_cache_dir as print',
    'import platformdirs as __builtins__','a=U;print(a("a"))','from platformdirs import PlatformDirs')]
invalid_names=['','.', '..', '/abs','a/b','a\\b','nul\x00','x\x1f','x\x7f','A'*256,'é'*128]
invalid_env=[(None,None),('',None),('relative',None),('relative','/cache'),(b'/x\xff',None),('/'+'x'*4096,'/cache'),
             ('/bad\nname',None),('/home','relative'),('/home','/bad\x1f'),('/home',b'/bad\xff'),('/home','/'+'x'*4096)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='platformdirs-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import platformdirs,importlib.metadata as m;assert m.version("platformdirs")=="4.16.0";assert platformdirs.PlatformDirs.__module__=="platformdirs.unix"'],root,reference))
    def paths(n,src):
        cwd=root/str(n);cwd.mkdir();py=cwd/'fixture.py';py.write_text(src);return cwd,py
    def compile_modes(n,src):
        cwd,py=paths(n,src);rs=cwd/'code.rs';ok(run([sys.executable,converter,py,'-o',rs],cwd))
        outputs=[]
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=cwd/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],cwd));outputs.append(exe)
        return cwd,py,outputs
    cwd,py,outputs=compile_modes('valid',source)
    want=[]
    for home,xdg in conditions:
        isolate=cwd/'empty';isolate.mkdir(exist_ok=True)
        result=ok(run([sys.executable,py],isolate,changed_env(reference,home,xdg)));assert not result.stderr
        assert not list(isolate.iterdir());want.append(result.stdout)
    py.unlink()
    for exe in outputs:
        for (home,xdg),expected in zip(conditions,want):
            isolate=cwd/'empty';got=ok(run([exe],isolate,changed_env(native,home,xdg)))
            assert got.stdout==expected and not got.stderr and not list(isolate.iterdir()),(home,xdg,got.stdout,expected,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,src in enumerate(compile_rejects):
        cwd,py=paths('reject'+str(i),src);out=cwd/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rejected=run([sys.executable,converter,py,'-o',out],cwd)
        assert rejected.returncode and not rejected.stdout and b': error: ' in rejected.stderr and out.read_bytes()==old and not (cwd/'MUST_NOT_EXIST').exists(),(src,rejected.stderr,rejected.stdout)
        counts['atomic']+=1
    for i,name in enumerate(invalid_names):
        cwd,py,outputs=compile_modes('bad_name'+str(i),decl+f'print(U({name!r}))\n');py.unlink()
        for exe in outputs:
            got=run([exe],cwd,native)
            assert got.returncode and not got.stdout and b'fixture.py:2:' in got.stderr and b'platformdirs.user_cache_dir: appname' in got.stderr,got.stderr
            counts['runtime']+=1
    cwd,py,outputs=compile_modes('bad_env',decl+'print(U("a"))\n');py.unlink()
    for exe in outputs:
        for home,xdg in invalid_env:
            got=run([exe],cwd,changed_env(native,home,xdg))
            assert got.returncode and not got.stdout and b'fixture.py:2:' in got.stderr and b'platformdirs.user_cache_dir:' in got.stderr,got.stderr
            counts['runtime']+=1
    for i,src in enumerate(('import platformdirs\nprint(7)\n',decl+'print(7)\n','print(7)\n')):
        cwd,py=paths('unused'+str(i),src);r=ok(run([sys.executable,converter,py],cwd));assert b'mod py_platformdirs {' not in r.stdout;counts['unused']+=1
print(counts)
