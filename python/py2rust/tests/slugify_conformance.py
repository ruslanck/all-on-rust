#!/usr/bin/env python3
"""Bounded independently authored ASCII slug rules vs pinned python-slugify 9.2.1."""
import argparse, hashlib, os, random, subprocess, sys, tempfile, zipfile
from pathlib import Path,PurePosixPath
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference',type=Path,required=True)
p.add_argument('--dependency',type=Path,required=True)
args=p.parse_args(); converter=args.converter.resolve(); wheel=args.reference.resolve(); dep=args.dependency.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='e8632a79ae1acda22ce0fc0d57e996dcd996fcb8fab6e4bfdf94c60ad7bfa0d8'
assert hashlib.sha256(dep.read_bytes()).hexdigest()=='1311f10e8b895935241623731c2ba64f4c455287888b18189350b67134a822e8'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='import slugify as U\nfrom slugify import slugify as S\n'
allowed=list('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 \t\r\n-_./!?:;')
fixtures=[prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
print(S(seen('  Hello WORLD  ')),U.slugify('A-B__C'),S(''))
print(S('! Test / File: 123; . Name?'))
print(S(' -_.!? / ;: '),S('x\\t\\r\\ny'))
''']
cases=['','A'*4096,'- '*2048,'A_-.'*1024,'Hello',' -- A   B -- ','123/45','a\t\r\nb',''.join(allowed)]+allowed
fixtures.append(prefix+''.join(f'print(S({data!r}))\n' for data in cases))
rng=random.Random(113);operations=0
for group in range(5):
    code=[prefix]
    for i in range(120):
        data=''.join(rng.choice(allowed) for _ in range(rng.randint(0,100)))
        code.append(f'print(S({data!r}))\n');operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'S()', 'S(1)', 'S(True)','S(b"abc")','S(None)', 'S("a",True)','S(text="a")','S(*["a"])',
    'S("a",separator="-")','S("a",allow_unicode=True)','S("a",**{})','from slugify import *',
    'from slugify import smart_truncate','from slugify import slugify as print',
    'import slugify as __annotations__','S(open("MUST_NOT_EXIST","w"))',
)]
errors=[prefix+f'print(S({data!r}))\n' for data in (
    'a&b','&amp;','&#33;','<a>','a,b','1,000','a\'b','a"b','a#b','a+b','a\\b','a\x00b','a\v','a\f','кириллица','é','😀','a'*4097,
)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='slugify-verify-') as tmp:
    root=Path(tmp);ref=root/'reference';ref.mkdir()
    # Pinned packages are only loaded as CPython behavioral oracles in this
    # temporary directory, never used to generate or ship Rust source/data.
    for archive in (wheel,dep):
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                name=PurePosixPath(member.filename);assert not name.is_absolute() and '..' not in name.parts and not member.is_dir() and member.file_size<60_000_000
                dst=ref.joinpath(*name.parts);dst.parent.mkdir(parents=True,exist_ok=True);assert not dst.exists();dst.write_bytes(z.read(member))
    refenv=env|{'PYTHONPATH':str(ref)}
    ok(run([sys.executable,'-S','-c','import slugify; from importlib.metadata import version; assert version("python-slugify")=="9.2.1" and version("text-unidecode")=="1.3"'],root,refenv))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,'-S',path],d,refenv));assert not want.stderr;path.unlink()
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
    for i,(source,used) in enumerate((('print(1)',False),('import slugify\nprint(1)',False),(prefix+'print(S("hello"))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_slugify {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random inputs',operations)
