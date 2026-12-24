#!/usr/bin/env python3
"""Bounded ASCII/UTF-8 recognizer versus actual installed charset-normalizer 3.5.3."""
import argparse, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
args=p.parse_args(); converter=args.converter.resolve()
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='import charset_normalizer as C\nfrom charset_normalizer import from_bytes as F\n'
BOM=b'\xef\xbb\xbf'
fixtures=[prefix+'''def seen(b: bytes)->bytes:
    print(len(b))
    return b
s=C.from_bytes(seen(b"Hello, world!")).best().encoding
print(s,len(s),bool(s))
print(F(b"").best().encoding,F(b"\\xef\\xbb\\xbf").best().encoding)
print(F(b"\\xd0\\xbc\\xd0\\xb8\\xd1\\x80").best().encoding)
print(F(b"\\r\\t\\n").best().encoding)
''']
cases=[b'',BOM,b'Hello!',b'aabc???',b'\t\n\r',b' ',BOM+b'\t\r\n',b'A'*2560,BOM+b'A'*2557,
       b'AA!?abcdefg', 'привет, мир!'.encode(),('я'*23).encode(),('я '*853).encode()]
# .!? count must be <30%; replace deliberately excluded case above.
cases[3]=b'aabcdefg???'
letters=''.join(chr(i) for i in range(0x430,0x450))+'ё'
cases += [s.encode() for s in letters]
cases += [BOM+s.encode() for s in letters]
fixtures.append(prefix+''.join(f'print(F({data!r}).best().encoding)\n' for data in cases))
rng=random.Random(107);operations=0
for group in range(5):
    code=[prefix]
    for i in range(120):
        cyr=i%2==0
        alphabet=letters if cyr else 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890'
        words=[''.join(rng.choice(alphabet) for _ in range(rng.randint(1,16))) for _ in range(rng.randint(3,10))]
        text=rng.choice([' ','\t','\n','\r','; ']).join(words)
        if 'coding' in text.lower() or 'charset' in text.lower():continue
        if i%7==0:text+='!'
        data=text.encode(); data=BOM+data if i%5==0 else data
        code.append(f'print(F({data!r}).best().encoding)\n');operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'F()', 'F(b"abc")','F(b"abc").best()','F(b"abc").best().language','F(1).best().encoding',
    'F("abc").best().encoding','F(True).best().encoding','F(None).best().encoding',
    'F(b"abc",steps=1).best().encoding','F(b"abc",1).best().encoding',
    'F(sequences=b"abc").best().encoding','F(*[1]).best().encoding','F(b"abc",**{}).best().encoding',
    'F(b"abc").best(1).encoding','F(b"abc").best(x=1).encoding','F(b"abc").best(**{}).encoding',
    'from charset_normalizer import *','from charset_normalizer import detect','from charset_normalizer import from_bytes as print',
    'from charset_normalizer import from_bytes as __builtins__','import charset_normalizer as __annotations__',
    'F(open("MUST_NOT_EXIST","w")).best().encoding',
)]
errors=[prefix+f'print(F({data!r}).best().encoding)\n' for data in (
    b'abc\x00',b'\x1b',b'\x7f',b'coding: latin-1',b'CHARSET: UTF-8',b'\xff',b'\xc0\xaf',
    b'a!\n\n\n\n',b'???',b'abc!!!',b'a'*2561,BOM+b'a'*2558,BOM+BOM,b'+/v8-123',
    'é'.encode(),'привет1'.encode(),'привет a'.encode(),'Привет'.encode(),('я'*24).encode(),'漢字'.encode(),
)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='charset-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import charset_normalizer; assert charset_normalizer.__version__=="3.5.3"'],root))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,path],d));assert not want.stderr;path.unlink()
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
            assert got.returncode!=0 and b'ValueError: outside supported charset_normalizer' in got.stderr and b'fixture.py:3:' in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import charset_normalizer\nprint(1)',False),(prefix+'print(F(b"hello").best().encoding)',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_charset_normalizer {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random inputs',operations)
