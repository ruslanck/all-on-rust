#!/usr/bin/env python3
"""Bounded chardet ASCII projections versus verified 7.7.0 pure wheel, no install."""
import argparse, hashlib, os, random, subprocess, sys, tempfile, zipfile
from pathlib import Path,PurePosixPath
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference',type=Path,required=True)
args=p.parse_args(); converter=args.converter.resolve(); wheel=args.reference.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='11cf9b719ea3675a2a7d8a3071bbe4d7ea24b26bfe39a51588d515ddd05cacad'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='import chardet as C\nfrom chardet import detect as D\n'
magic=[b'GIF87a',b'GIF89a',b'8BPS',b'qoif',b'BM',b'ID3',b'MThd',b'OggS',b'fLaC',b'BZh',b'%PDF-',b'ARROW1',b'PAR1',b'dex\n',b'MZ',b'wOFF',b'wOF2',b'OTTO',b'RIFF',b'FORM']
alphabet=bytes(x for x in [9,10,13,*range(32,127)] if x not in b'+~<#')
fixtures=[prefix+'''def seen(b: bytes)->bytes:
    print(len(b))
    return b
s=C.detect(seen(b"Hello, world!"))["encoding"]
f=D(seen(b"hello"))["confidence"]
m=D(b"hello")["mime_type"]
print(s,len(s),bool(s),f,f*2.0,m)
print(D(b"\\t\\r\\n")["encoding"])
''']
def projection(data):
    return f'print(D({data!r})["encoding"], D({data!r})["confidence"], D({data!r})["mime_type"])\n'
cases=[b'Hello!',b' ',b'\t\n\r',b'A'*4096,b'a'*256+b'ustar ',b'a'*258+b'ustar ',b'hello coding: utf-8',b'charset=latin-1',b'\r\nline2\t',b'hello world',*[bytes([x]) for x in alphabet]]
fixtures.append(prefix+''.join(projection(d) for d in cases))
rng=random.Random(108);operations=0
for group in range(5):
    code=[prefix]
    for i in range(120):
        data=bytes(rng.choice(alphabet) for _ in range(rng.randint(1,150)))
        if any(data.startswith(m) for m in magic):continue
        code.append(projection(data));operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'D()', 'D(b"abc")','D(b"abc")["language"]','D(b"abc")["other"]','D(b"abc")[0]',
    'k="encoding";D(b"abc")[k]','D(b"abc")[0:1]','D(1)["encoding"]','D("abc")["encoding"]','D(True)["encoding"]','D(None)["encoding"]',
    'D(b"abc",compat_names=False)["encoding"]','D(b"abc",1)["encoding"]','D(byte_str=b"abc")["encoding"]','D(*[1])["encoding"]','D(b"abc",**{})["encoding"]',
    'D(b"abc").get("encoding")','from chardet import *','from chardet import detect_all','from chardet import detect as print',
    'from chardet import detect as __builtins__','import chardet as __annotations__','D(open("MUST_NOT_EXIST","w"))["encoding"]',
)]
errors=[prefix+f'print(D({data!r})[{field!r}])\n' for data in (
    b'',b'abc\x00',b'\x1b',b'\x7f',b'\xff',b'\xef\xbb\xbfhello',b'+ZeVnLIqe-',b'~{abcd~}',b'<meta charset=utf-8>',b'#coding:latin-1',
    b'a'*4097,b'a'*257+b'ustar ',*magic,
) for field in ('encoding','confidence','mime_type')]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='chardet-verify-') as tmp:
    root=Path(tmp);ref=root/'reference';ref.mkdir()
    with zipfile.ZipFile(wheel) as z:
        for member in z.infolist():
            name=PurePosixPath(member.filename);assert not name.is_absolute() and '..' not in name.parts and not member.is_dir() and member.file_size<60_000_000
            dst=ref.joinpath(*name.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read(member))
    refenv=env|{'PYTHONPATH':str(ref)}
    ok(run([sys.executable,'-c','import chardet; assert chardet.__version__=="7.7.0"'],root,refenv))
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
            assert got.returncode!=0 and b'ValueError: outside supported chardet' in got.stderr and b'fixture.py:3:' in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import chardet\nprint(1)',False),(prefix+'print(D(b"hello")["encoding"])',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_chardet {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random inputs',operations)
