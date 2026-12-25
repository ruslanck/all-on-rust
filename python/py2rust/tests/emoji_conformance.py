#!/usr/bin/env python3
"""Bounded emoji demojize versus verified 2.16.0 pure wheel, no install."""
import argparse, hashlib, os, random, subprocess, sys, tempfile, zipfile
from pathlib import Path,PurePosixPath
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference',type=Path,required=True)
args=p.parse_args(); converter=args.converter.resolve(); wheel=args.reference.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='c4230d80640def9071599ff56b1b5950fe13a2a94c0da98c5deab12431b24330'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='import emoji as E\nfrom emoji import demojize as D\n'
tokens=['😀', '😃', '😄', '😁', '😆', '😅', '😂', '🤣', '😊', '🙂', '🙃', '😉', '😍', '🥰', '😘', '😎', '🤔', '😢', '😭', '😡', '😴', '👍', '👎', '🙏', '👋', '👏', '💪', '🔥', '🎉', '✅', '❌', '⚠', '⚠️', '❤️', '❤', '♥', '♥️', '⭐', '🚀', '🐍', '🐶', '🐱', '🍎', '🍕', '☕', '💡', '💻', '👩', '👨', '🧑', '👩\u200d💻', '👨\u200d💻', '🧑\u200d💻', '👍🏻', '👍🏼', '👍🏽', '👍🏾', '👍🏿', '🇷🇺', '🇺🇸', '🇨🇳', '🇩🇪', '1️⃣', '1⃣', '#️⃣', '#⃣', '*️⃣', '*⃣', '0️⃣', '0⃣', '2️⃣', '2⃣', '3️⃣', '3⃣', '4️⃣', '4⃣', '5️⃣', '5⃣', '6️⃣', '6⃣', '7️⃣', '7⃣', '8️⃣', '8⃣', '9️⃣', '9⃣']
assert len(tokens)==86 and len(set(tokens))==86
plain=[chr(c) for c in range(128)]+[chr(c) for c in range(0x410,0x450)]+['Ё','ё']
fixtures=[prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
s=E.demojize(seen('Привет 😀❤️👍🏽'),language='en')
print(s,len(s),bool(s))
print(D('abc1️⃣🇷🇺👩‍💻'))
print(D(''),D('plain 123 # *'))
''']
cases=['','😀'*1024,'Я'*2048,'a'*4096,'hello','Привет',''.join(tokens),'1️⃣2⃣#️⃣*⃣',*tokens,*plain]
fixtures.append(prefix+''.join(f'print(D({data!r}))\n' for data in cases))
rng=random.Random(109);operations=0
for group in range(5):
    code=[prefix]
    for i in range(120):
        data=''.join(rng.choice(tokens+plain) for _ in range(rng.randint(0,100)))
        code.append(f'print(D({data!r},language="en"))\n');operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'D()', 'D(1)', 'D(True)','D(b"abc")','D(None)', 'D("a","b")','D(string="a")','D(*["a"])',
    'D("a",language="ru")','lang="en";D("a",language=lang)','D("a",delimiters=("_","_"))',
    'D("a",version=1)','D("a",handle_version="")','D("a",**{})','D("a",language=True)',
    'from emoji import *','from emoji import emojize','from emoji import demojize as print',
    'from emoji import demojize as __builtins__','import emoji as __annotations__','D(open("MUST_NOT_EXIST","w"))',
)]
errors=[prefix+f'print(D({data!r}))\n' for data in (
    '🦄','é','\u200d','\ufe0e','\ufe0f','👍\u200d😀','👩\u200d','🇷','🇬🇧','1\ufe0f','\u20e3','👍🏼\ufe0f',
    '😀'*1024+'a','Я'*2048+'a','a'*4097,'hello🦄hello','😀\ufe0f','🧑\u200d','🏻','👍🏻🏻',
)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='emoji-verify-') as tmp:
    root=Path(tmp);ref=root/'reference';ref.mkdir()
    with zipfile.ZipFile(wheel) as z:
        for member in z.infolist():
            name=PurePosixPath(member.filename);assert not name.is_absolute() and '..' not in name.parts and not member.is_dir() and member.file_size<60_000_000
            dst=ref.joinpath(*name.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read(member))
    refenv=env|{'PYTHONPATH':str(ref)}
    ok(run([sys.executable,'-c','import emoji; assert emoji.__version__=="2.16.0"'],root,refenv))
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
            assert got.returncode!=0 and b'ValueError: outside supported emoji' in got.stderr and b'fixture.py:3:' in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import emoji\nprint(1)',False),(prefix+'print(D("hello"))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_emoji {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random inputs',operations)
