#!/usr/bin/env python3
"""Bounded default wcwidth and wcswidth versus verified 0.9.6 pure wheel, no install."""
import argparse, hashlib, os, random, subprocess, sys, tempfile, zipfile
from pathlib import Path,PurePosixPath
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference',type=Path,required=True)
args=p.parse_args(); converter=args.converter.resolve(); wheel=args.reference.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='a1e564ff7fc57c735e8d798048c2be7ccad6f6e8caa5e2e44979ec56b98aa85c'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='import wcwidth as W\nfrom wcwidth import wcwidth as S,wcswidth as T\n'
fixtures=[prefix+"""def seen(s: str)->str:
    print(len(s))
    return s
print(S(seen('宽')),S(''),S('\\0'),S('\\u0301'),S('\\x1b'),W.wcwidth('a'))
print(T('a\\u0301'),T('👩‍💻'),T('🇺🇸'),T('👍🏽'),T('☀️'),T('😀︎'),T('क्‍ष'),T('a\\u200d\\x01'))
print(W.wcswidth(''),T('a\\n'),T('漢字'))
"""]
cases=['','😀'*1024,'Я'*2048,'a'*4096,'hello','Привет','漢字','👨‍👩‍👧‍👦','क्‍ष','1️⃣','🇷🇺🇺','👍🏽','a\u0301','☀️','😀︎','\u200d','\u200d\x01','\x7f','\u0080','\u200d\ufe0f','\U0010ffff']
scalars=[chr(c) for c in range(256)]+list('Яёи漢宽😀👍🏽🇷🇺क्‍ष☀️︎')+['\u0301','\u200d','\U0010ffff','\u093e']
fixtures.append(prefix+''.join(f'print(T({data!r}))\n' for data in cases)+''.join(f'print(S({data!r}))\n' for data in scalars))
rng=random.Random(110);operations=0
for group in range(5):
    code=[prefix]
    for i in range(120):
        data=''.join(rng.choice(scalars[160:]) if rng.randrange(2) else chr(rng.choice([rng.randrange(0xd800),rng.randrange(0xe000,0x110000)])) for _ in range(rng.randint(0,100)))
        code.append(f'print(T({data!r}))\n');operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'S()', 'S(1)', 'S(True)','S(b"abc")','S(None)', 'S("a","auto")','S(wc="a")','S(*["a"])',
    'S("a",unicode_version="18.0.0")','S("a",ambiguous_width=1)','T("a",1)','T("a",n=None)','T("a",**{})',
    'from wcwidth import *','from wcwidth import wcstwidth','from wcwidth import wcwidth as print',
    'import wcwidth as __annotations__','T(open("MUST_NOT_EXIST","w"))',
)]
errors=[prefix+f'print({name}({data!r}))\n' for name,data in (
    ('S','ab'),('S','a\u0301'),('S','😀😀'),('T','😀'*1024+'a'),('T','Я'*2048+'a'),('T','a'*4097),
)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='wcwidth-verify-') as tmp:
    root=Path(tmp);ref=root/'reference';ref.mkdir()
    with zipfile.ZipFile(wheel) as z:
        for member in z.infolist():
            name=PurePosixPath(member.filename);assert not name.is_absolute() and '..' not in name.parts and not member.is_dir() and member.file_size<60_000_000
            dst=ref.joinpath(*name.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read(member))
    refenv=env|{'PYTHONPATH':str(ref)}
    ok(run([sys.executable,'-c','import wcwidth; assert wcwidth.__version__=="0.9.6" and wcwidth.list_versions()==("18.0.0",)'],root,refenv))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,path],d,refenv));assert not want.stderr;path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native))
            assert (got.stdout,got.stderr)==(want.stdout,b''),(mode,source[:200],got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,path=paths('bad'+str(i),source);rs=d/'code.rs';got=run([sys.executable,converter,path,'-o',rs],d)
        assert got.returncode!=0 and not rs.exists() and not (d/'MUST_NOT_EXIST').exists(),(source,got)
        rs.write_bytes(b'old');again=run([sys.executable,converter,path,'-o',rs],d)
        assert again.returncode!=0 and rs.read_bytes()==b'old',(source,again)
        counts['atomic']+=1
    for i,source in enumerate(errors):
        d,path,rs=translate('err'+str(i),source);path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode!=0 and b'ValueError:' in got.stderr and b'fixture.py:3:' in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import wcwidth\nprint(1)',False),(prefix+'print(T("hello"))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_wcwidth {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random inputs',operations)
