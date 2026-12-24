#!/usr/bin/env python3
"""Compare bounded frozendict against verified official frozendict 2.5.1 wheel."""
import argparse, hashlib, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference-wheel',required=True,type=Path)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='b6e602e286b912beca1e12615f50eda6c74646b440c8cfde34221adee6c98c5e'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
ref=env|{'PYTHONPATH':str(wheel)}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='from frozendict import frozendict as F\n'
fixtures=[prefix+'''import frozendict as fd
def key(s: str)->str:
    print("key",s)
    return s
def val(n: int)->int:
    print("val",n)
    return n
a=fd.frozendict({key("x"):val(1),key("y"):val(2),key("x"):val(3)})
alias=a
a=F()
print(alias.get(key("x"),val(4)),alias.get(key("z"),val(5)),alias["x"],len(alias),len(a),bool(alias),bool(a))
print(F({"x":1}).get("x",9))
''',prefix+'''m=F({"a":1,"b":2,"":-3,"\\x00":0,"🏴":-170141183460469231731687303715884105728})
a=m
m=F({"🏴":170141183460469231731687303715884105727})
print(m["🏴"],a["🏴"],a.get("",8),a.get("\\x00",-1),len(m),a.get("missing",-170141183460469231731687303715884105728))
''',prefix+'''a=F({"a":1,"a":2,"b":+3,"c":-4})
print(a["a"],a["b"],a["c"],len(a))
m=F({})
print(len(m),bool(m))
if F({"x":1}):
    print("true")
print(F().get("x",123))
''',prefix+f'm=F({{"{("😃"*1024)}":-1}})\nprint(m.get("{("😃"*1024)}",2),m["{("😃"*1024)}"])\n']
mapping='{'+','.join(repr("k"+str(i))+':'+str(i) for i in range(4096))+'}'
fixtures.append(prefix+'m=F('+mapping+')\nprint(len(m),m["k4095"],m.get("k4095",-8),m.get("missing",-8))\n')
rng=random.Random(103);operations=0
for seq in range(4):
    code=[prefix];items={};entries=[]
    for j in range(150):
        k=f'key{rng.randrange(80)}\u05d0'
        v=rng.randint(-(1<<127),(1<<127)-1)
        entries.append(f'{k!r}:{v!r}');items[k]=v
        operations+=1
    code.append('m=F({'+','.join(entries)+'})\nold=m\nm=F()\n')
    for j in range(60):
        k=f'key{rng.randrange(110)}\u05d0'
        v=rng.randint(-1000,1000)
        code.append(f'print(old.get({k!r},{v!r}),m.get({k!r},{v!r}),len(old))\n')
        operations+=1
    for k,v in items.items():
        code.append(f'print(old[{k!r}])\n')
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'F(1)','F(True)','F(None)','F({1:2})','F({"a":"b"})','F({"a":True})',
    'F(a=1)','F([("a",1)])','F({}, {})','F(**{"a":1})','F({**{}})',
    'm=F();m["a"]=1','m=F();del m["a"]','m=F();m.clear()','m=F();m.set("a",2)',
    'm=F();print(m==m)','m=F();print(m is m)','m=F();print("a" in m)',
    'm=F();print(m)','m=F();print(str(m))','m=F();print(f"{m}")','m=F();print(m[0])',
    'm=F();print(m[:1])','m=F();\nfor v in m:\n    print(v)','from frozendict import FrozenDict',
    'from frozendict import *','from frozendict import frozendict as print','__builtins__=F()',
    'F({"a":open("MUST_NOT_EXIST","w")})','m=F();m.get("a",True)','m=F();m.get("a")',
    'm=F();m.get(1,2)','m=F();m.get(key="a",default=1)','m=F();m.get("a",default=1)',
    'm=F();m.get("a",None)','m=F();m.get("a","default")','m=F();m.get()',
)]
bad.append(prefix+'F({'+','.join(['"a":1']*4097)+'})\n')
errors=[(prefix+'m=F({"a":1})\nprint(m["x"])\n','KeyError: missing frozendict key',3,'KeyError'),
        (prefix+'m=F({'+repr("x"*4097)+':1})\n','frozendict: key exceeds subset limit',2,None),
        (prefix+'m=F({'+repr("😃"*1025)+':1})\n','frozendict: key exceeds subset limit',2,None),
        (prefix+'m=F()\nprint(m['+repr("x"*4097)+'])\n','frozendict: key exceeds subset limit',3,None),
        (prefix+'m=F()\nprint(m.get('+repr("x"*4097)+',1))\n','frozendict: key exceeds subset limit',3,None),
        (prefix+'m=F({'+repr("x"*4097)+':1,'+repr("x"*4097)+':2})\n','frozendict: key exceeds subset limit',2,None)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='frozendict-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import frozendict,importlib.metadata; assert importlib.metadata.version("frozendict")=="2.5.1"; assert ".whl" in frozendict.__file__'],root,ref))
    def paths(n,source):
        d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(source);return d,path
    def translate(n,source):
        d,path=paths(n,source);rs=d/'code.rs';ok(run([sys.executable,converter,path,'-o',rs],d));return d,path,rs
    for i,source in enumerate(fixtures):
        d,path,rs=translate(i,source);want=ok(run([sys.executable,path],d,ref));assert not want.stderr;path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=ok(run([exe],d,native))
            assert (got.stdout,got.stderr)==(want.stdout,b''),(mode,source[:200],got.stdout,want.stdout,got.stderr)
            counts['runs']+=1;counts['stdout']+=len(got.stdout)
    for i,source in enumerate(bad):
        d,path=paths('bad'+str(i),source);rs=d/'code.rs'
        result=run([sys.executable,converter,path,'-o',rs],d)
        assert result.returncode!=0 and not rs.exists() and not result.stdout and not (d/'MUST_NOT_EXIST').exists(),(source,result)
        assert b'Traceback' not in result.stderr,result.stderr
        rs.write_bytes(b'old')
        again=run([sys.executable,converter,path,'-o',rs],d)
        assert again.returncode!=0 and rs.read_bytes()==b'old',(source,again)
        counts['atomic']+=1
    for i,(source,token,line,error) in enumerate(errors):
        d,path,rs=translate('err'+str(i),source)
        if error:
            want=run([sys.executable,path],d,ref);assert want.returncode!=0 and error.encode() in want.stderr,want
        path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode!=0 and token.encode() in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import frozendict\nprint(1)',False),(prefix+'print(len(F()))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_frozendict {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random input pairs and queries',operations)
