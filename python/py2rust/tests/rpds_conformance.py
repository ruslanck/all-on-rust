#!/usr/bin/env python3
"""Compare bounded rpds.HashTrieMap against verified rpds-py 2026.9.1 wheel."""
import argparse, hashlib, os, random, subprocess, sys, tempfile, zipfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference-wheel',required=True,type=Path)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='addeda51556dac7c1a2f14cda62db8b621cd12afba3091d03a96c72932387eab'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='from rpds import HashTrieMap as M\n'
fixtures=[prefix+'''import rpds as I
def key(s: str)->str:
    print("key",s)
    return s
def val(n: int)->int:
    print("val",n)
    return n
a=M({key("x"):val(1),key("y"):val(2),key("x"):val(3)})
alias=a
b=a.insert(key("x"),val(4))
c=b.insert("z",5).insert("空",6)
a=I.HashTrieMap()
print(alias["x"],b["x"],c["z"],c["空"],len(alias),len(c),len(a),bool(c),bool(a))
print(M({"x":1}).insert("x",9)["x"])
''',prefix+'''m=M({"a":1,"b":2,"":-3,"\x00":0,"🏴":-170141183460469231731687303715884105728})
a=m
m=m.insert("🏴",170141183460469231731687303715884105727)
print(m["🏴"],a["🏴"],m[""],m["\x00"],len(m))
'''.replace('\x00','\\x00'),prefix+'''a=M({"a":1,"a":2,"b":+3,"c":-4})
print(a["a"],a["b"],a["c"],len(a))
m=M()
print(len(m),bool(m))
m.insert("x",1)
print(len(m),bool(m))
if m.insert("x",1):
    print("true")
''',prefix+f'm=M({{"{("😃"*1024)}":-1}})\nn=m.insert("{("😃"*1024)}",2)\nprint(m["{("😃"*1024)}"],n["{("😃"*1024)}"])\n']
# Full capacity literal source and old object retention under replacement.
mapping='{'+','.join(repr("k"+str(i))+':'+str(i) for i in range(4096))+'}'
fixtures.append(prefix+'m=M('+mapping+')\nn=m.insert("k4095",-8)\nprint(len(m),len(n),m["k4095"],n["k4095"])\n')
# Reproducible randomized insert histories.
rng=random.Random(102);operations=0
for seq in range(12):
    code=[prefix];items={};entries=[]
    for j in range(150):
        k=f'key{rng.randrange(80)}\u05d0'
        v=rng.randint(-(1<<127),(1<<127)-1)
        entries.append(f'{k!r}:{v!r}');items[k]=v
        operations+=1
    code.append('m=M({'+','.join(entries)+'})\nold=m\n')
    for j in range(60):
        k=f'key{rng.randrange(110)}\u05d0'
        v=rng.randint(-1000,1000)
        code.append(f'm=m.insert({k!r},{v!r})\nprint(m[{k!r}],len(m))\n')
        operations+=1
    for k,v in items.items():
        code.append(f'print(old[{k!r}])\n')
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'M(1)','M(True)','M(None)','M({1:2})','M({"a":"b"})','M({"a":True})',
    'M(a=1)','M([("a",1)])','M({}, {})','M(**{"a":1})','M({**{}})',
    'm=M();m["a"]=1','m=M();del m["a"]','m=M();m.clear()','m=M();m.delete("a")','m=M();m.remove("a")','m=M();m.get("a")','m=M();m.get("a",0)','m=M();m.update({"a":2})','m=M();m.items()','m=M();m.keys()',
    'm=M();print(m==m)','m=M();print(m is m)','m=M();print("a" in m)',
    'm=M();print(m)','m=M();print(str(m))','m=M();print(f"{m}")','m=M();print(m[0])',
    'm=M();print(m[:1])','m=M();\nfor v in m:\n    print(v)','from rpds import HashTrieSet',
    'from rpds import *','from rpds import HashTrieMap as print','__builtins__=M()',
    'M({"a":open("MUST_NOT_EXIST","w")})','m=M();m.insert("a",True)','m=M();m.insert("a")',
    'm=M();m.insert(1,2)','m=M();m.insert(*["a",1])','m=M();m.insert(key="a",value=1)','m=M();m.insert("a",value=1)',
)]
bad.append(prefix+'M({'+','.join(['"a":1']*4097)+'})\n')
errors=[(prefix+'m=M({"a":1})\nprint(m["x"])\n','KeyError: missing rpds.HashTrieMap key',3,'KeyError'),
        (prefix+'m=M({'+repr("x"*4097)+':1})\n','rpds.HashTrieMap: key exceeds subset limit',2,None),
        (prefix+'m=M({'+repr("😃"*1025)+':1})\n','rpds.HashTrieMap: key exceeds subset limit',2,None),
        (prefix+'m=M()\nprint(m['+repr("x"*4097)+'])\n','rpds.HashTrieMap: key exceeds subset limit',3,None),
        (prefix+'m=M()\nm.insert('+repr("x"*4097)+',1)\n','rpds.HashTrieMap: key exceeds subset limit',3,None),
        (prefix+'m=M('+mapping+')\nm.insert("new",1)\n','rpds.HashTrieMap: entry count exceeds subset limit',3,None)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}; digest=hashlib.sha256()
with tempfile.TemporaryDirectory(prefix='rpds-verify-') as tmp:
    root=Path(tmp)
    reference=root/'reference';reference.mkdir()
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            q=Path(name)
            assert not q.is_absolute() and '..' not in q.parts and q.parts[0] in ('rpds','rpds_py-2026.9.1.dist-info'),name
        z.extractall(reference)
    ref=env|{'PYTHONPATH':str(reference)}
    ok(run([sys.executable,'-S','-c','import rpds,importlib.metadata; assert importlib.metadata.version("rpds-py")=="2026.9.1" and rpds.HashTrieMap.__module__=="rpds"'],root,ref))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,'-S',path],d,ref));assert not want.stderr;path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native))
            assert (got.stdout,got.stderr)==(want.stdout,b''),(mode,source[:200],got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout);digest.update(got.stdout)
    for i,source in enumerate(bad):
        d,path=paths('bad'+str(i),source);rs=d/'code.rs'
        direct=run([sys.executable,converter,path],d)
        assert direct.returncode!=0 and not direct.stdout and b'Traceback' not in direct.stderr,direct.stderr
        counts['atomic']+=1
        result=run([sys.executable,converter,path,'-o',rs],d)
        assert result.returncode!=0 and not rs.exists() and not result.stdout and not (d/'MUST_NOT_EXIST').exists(),(source,result)
        assert b'Traceback' not in result.stderr,result.stderr
        rs.write_bytes(b'old')
        again=run([sys.executable,converter,path,'-o',rs],d)
        assert again.returncode!=0 and rs.read_bytes()==b'old',(source,again)
        counts['atomic']+=2
    for i,(source,token,line,error) in enumerate(errors):
        d,path,rs=translate('err'+str(i),source)
        if error:
            want=run([sys.executable,'-S',path],d,ref);assert want.returncode!=0 and error.encode() in want.stderr,want
        path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode!=0 and token.encode() in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import rpds\nprint(1)',False),(prefix+'print(len(M()))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_rpds {' in got.stdout)==used
        counts['unused']+=1
print('PASS rpds:',counts,'random input pairs',operations,'SHA',digest.hexdigest())
