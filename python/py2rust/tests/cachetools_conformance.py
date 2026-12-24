#!/usr/bin/env python3
"""Compare bounded LRUCache against verified cachetools 8.0.5."""
import argparse, hashlib, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference-wheel',required=True,type=Path)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='bfde872a3964b249d4d8ff61a426010e44b2fa95c1984685831f84ceb678dca6'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
ref=env|{'PYTHONPATH':str(wheel)};native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='from cachetools import LRUCache as C\n'
fixtures=[prefix+'''import cachetools as M
from threading import Event
def val(n: int) -> int:
    print("value",n)
    return n
def key(s: str) -> str:
    print("key",s)
    return s
c=C(maxsize=2)
print(c.maxsize,c.currsize,len(c),bool(c))
c[key("a")]=val(1)
c[key("b")]=val(2)
b=c
print("a" in b, "x" not in b)
print(b["a"])
c["c"]=3
print("b" in c,b["c"],len(c))
b["a"]=7
c["d"]=8
print("c" in c,c["a"],c["d"],c.currsize)
del b["a"]
print(len(c),bool(b))
b.clear()
print(len(c),bool(c))
c=M.LRUCache(0)
print(c.maxsize,c.currsize,len(c),bool(c),"" in c)
e=Event()
e.clear()
print(e.is_set())
''',prefix+'''c=C(4096)
for i in range(4096):
    c[str(i)]=i
print(len(c),c["0"],c["4095"])
c["new"]=1
print(len(c),"1" not in c,"0" in c,c["new"])
c[""]= -170141183460469231731687303715884105728
c["\u043a\u043b\u044e\u0447"]=170141183460469231731687303715884105727
print(c[""], c["\u043a\u043b\u044e\u0447"])
c.clear()
print(c.currsize)
''',prefix+'c=C(1)\nk='+repr('界'*1365+'x')+'\nc[k]=9\nprint(k in c,c[k],len(c))\n']
# Generate reproducible trusted source with membership and reads distinguished.
rng=random.Random(99);steps=0
for cap in (1,2,3,7):
    code=[prefix,f'c=C({cap})\n','alias=c\n']
    live={};order=[]
    keys=['','a','b','c','d','e','\x00','ки','界','q"','x\\y']
    for i in range(150):
        k=rng.choice(keys);r=rng.randrange(5);kr=repr(k)
        if r==0 or not live:
            n=rng.randrange(-1000,1000);code.append(f'alias[{kr}]={n}\n')
            if k in live:order.remove(k)
            elif len(live)==cap:del live[order.pop(0)]
            live[k]=n;order.append(k)
        elif r==1:
            code.append(f'print({kr} in c)\n')
        elif r==2:
            k=rng.choice(list(live));code.append(f'print(c[{k!r}])\n');order.remove(k);order.append(k)
        elif r==3:
            k=rng.choice(list(live));code.append(f'del alias[{k!r}]\n');order.remove(k);del live[k]
        else:
            code.append('c.clear()\n');live.clear();order.clear()
        code.append(f'print(len(c),bool(alias),alias.currsize,{kr} in alias)\n');steps+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in ('C()', 'C(1,2)', 'C(1,getsizeof=None)','C(True)','C(1.0)','C("2")','C(**{"maxsize":1})','C(*[1])','c=C(1);c[1]=7','c=C(1);c["a"]=True','c=C(1);c["a"]="a"','c=C(1);c["a"]=1.0','c=C(1);print(c[1])','c=C(1);print(1 in c)','c=C(1);print(c==c)','c=C(1);print(c is c)','c=C(1);print(c)','c=C(1);print(c.get("x"))','c=C(1);c.clear(1)','c=C(1);print(c[:1])','c=C(1);c["a"]+=1','c=C(1);c["a"]=c["b"]=1','c=C(1);print(c.keys())','c=C(1);\nfor x in c:\n    print(x)','c=C(1);del c[1]','c=C(1);del c["a"],c["b"]','c=C(1);c.maxsize=2','from cachetools import FIFOCache','from cachetools import *','from cachetools import LRUCache as print','__builtins__=C(1)','c=C(1);c["a"]=open("MUST_NOT_EXIST","w")')]
errors=[(prefix+'c=C(-1)\n','maxsize outside subset range 0..4096',2,None),
 (prefix+'c=C(4097)\n','maxsize outside subset range 0..4096',2,None),
 (prefix+'c=C(0)\nc["a"]=1\n','ValueError: value too large',3,'ValueError: value too large'),
 (prefix+'c=C(1)\nprint(c["absent"])\n','KeyError: missing LRUCache key',3,'KeyError:'),
 (prefix+'c=C(1)\ndel c["absent"]\n','KeyError: missing LRUCache key',3,'KeyError:'),
 (prefix+'c=C(1)\nc['+repr('x'*4097)+']=1\n','key exceeds subset limit 4096 UTF-8 bytes',3,None)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='lru-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import cachetools; assert cachetools.__version__=="8.0.5"'],root,ref))
    def paths(n,source):
        d=root/str(n);d.mkdir();p=d/'fixture.py';p.write_text(source);return d,p
    def compile_modes(n,source):
        d,p=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,p,'-o',rs],d));return d,p,rs
    for i,source in enumerate(fixtures):
        d,p,rs=compile_modes(i,source);want=ok(run([sys.executable,p],d,ref));assert not want.stderr;p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native))
            assert (got.stdout,got.stderr)==(want.stdout,want.stderr),(i,mode,got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,p=paths('bad'+str(i),source);out=d/'code.rs';old=b'// prior output\n';out.write_bytes(old)
        rej=run([sys.executable,converter,p,'-o',out],d)
        assert rej.returncode and not rej.stdout and b': error: ' in rej.stderr and out.read_bytes()==old and not (d/'MUST_NOT_EXIST').exists(),(source,rej.stderr,rej.stdout)
        counts['atomic']+=1
    for i,(source,token,line,compare) in enumerate(errors):
        d,p,rs=compile_modes('err'+str(i),source)
        if compare:
            want=run([sys.executable,p],d,ref);assert want.returncode and compare.encode() in want.stderr and not want.stdout,want.stderr
        p.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode and token.encode() in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr and not got.stdout,got.stderr
            counts['runtime']+=1
    for i,source in enumerate(('import cachetools\nprint(7)\n',prefix+'print(7)\n','print(7)\n')):
        d,p=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,p],d));assert b'mod py_cachetools {' not in got.stdout;counts['unused']+=1
print(f"{counts['runs']} native runs, {counts['stdout']} exact output bytes; {counts['atomic']} atomic rejects, {counts['runtime']} runtime errors, {counts['unused']} unused-import checks; {steps} randomized operations")
