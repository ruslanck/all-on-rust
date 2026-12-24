#!/usr/bin/env python3
"""Compare bounded IDNA2008 adapter against verified official idna 3.22 wheel."""
import argparse,hashlib,os,random,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference',type=Path,required=True)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
reference=env|{'PYTHONPATH':str(wheel)}
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='import idna as I\nfrom idna import decode as D\n'
fixtures=[
prefix+"""from idna import encode as E
def seen(s: str)->str:
    print("seen",s)
    return s
a=E(seen("bücher.de"),uts46=False)
print(a,D(a),len(a),bool(a),a[-1])
print(I.encode("ABC.DE"), D(b"ABC.DE"),I.encode("москва.рф"))
print(D("XN--BCHER-KVA.DE."),I.encode("XN--BCHER-KVA.DE."))
print(D("москва.рф"),I.encode("ß"),D("xn--zca"))
""",
prefix+"""print(I.encode("a-b.example"),I.encode("a-b.example."))
print(D("AbC.Def"),D(b"AbC.Def."),D("aé.É".lower()) if False else D("aé.é"))
""".replace('D("aé.É".lower()) if False else D("aé.é")','D("aé.é")'),
]
domain=".".join(["a"*63,"b"*63,"c"*63,"d"*61])
fixtures.append(prefix+f"print(len(I.encode({domain!r})),len(I.encode({(domain+'.')!r})),len(D({domain!r})))\n")
letters=''.join(chr(i) for a,b in ((0xdf,0xf6),(0xf8,0xff),(0x430,0x44f),(0x451,0x451)) for i in range(a,b+1))
fixtures.append(prefix+''.join(f'print(I.encode({ch!r}),D(I.encode({ch!r})),D({ch!r}))\n' for ch in letters))
rng=random.Random(106);operations=0
for seq in range(5):
    code=[prefix]
    for j in range(120):
        # Deliberately keep label length below the encoded 63-byte bound.
        lbl=''.join(rng.choice('abcdefghijklm0123456789'+letters) for _ in range(rng.randint(1,12)))
        if j%3==0: lbl="a-"+lbl
        u=lbl+'.Example'+('.' if j%7==0 else '')
        code.append(f'a=I.encode({u!r})\nprint(a,D(a),D({u!r}))\n')
        operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'I.encode()', 'I.encode(1)', 'I.encode(True)', 'I.encode(b"a")','I.encode(None)',
    'I.encode("a",True)', 'I.encode("a",uts46=True)', 'I.encode("a",uts46=0)', 'I.encode("a",uts46=0.0)',
    'x=False\nI.encode("a",uts46=x)','I.encode("a",strict=False)', 'I.encode("a",std3_rules=False)',
    'I.encode("a",transitional=False)', 'I.encode(domain="a")', 'I.encode(*["a"])',
    'I.encode("a",**{})','I.encode(domain="a",uts46=False)', 'D()', 'D(True)','D(1)',
    'D("x",uts46=True)','D("x",False)','D("x",strict=False)','D(domain="x")',
    'from idna import *', 'from idna import alabel', 'from idna import encode as print','from idna import decode as __builtins__','import idna as __annotations__',
    'I.encode(open("MUST_NOT_EXIST","w"))',
)]
errors=[(prefix+f'print(I.encode({u!r}))\n','IDNAError: outside',3) for u in (
    '', '.', '..','a..b','a..','-a','a-','aa--b','xn--','xn--abc-','xn--abc',
    'bad_name','a/b','a:b','a\x00b','a。b','a．b','a｡b','é\u0301','Aé','É','漢字',
    '\u200d','a\u200cb','שלום','a'*64,'a'*4097,domain+'e','ü'*63,
)]
errors += [(prefix+'print(D(b"\\xff"))\n','IDNAError: decode bytes',3),
           (prefix+'print(D("xn--abc-"))\n','IDNAError: outside',3),
           (prefix+'print(D("xn--999999999999999999999999999999999999999999999999999999999"))\n','IDNAError: outside',3)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='idna-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import idna,sys; assert idna.__version__=="3.22"; assert idna.__file__.startswith(sys.argv[1])',str(wheel)],root,reference))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,path],d,reference));assert not want.stderr;path.unlink()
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
    for i,(source,token,line) in enumerate(errors):
        d,path,rs=translate('err'+str(i),source);path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode!=0 and token.encode() in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import idna\nprint(1)',False),(prefix+'print(I.encode("example.test"))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_idna {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random domains',operations)
