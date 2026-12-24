#!/usr/bin/env python3
"""Compare bounded multidict against verified official multidict 7.3.0 wheel."""
import argparse, hashlib, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference-wheel',required=True,type=Path)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='d1d864bdcc5bc0e1cbd1d0c2a4ade7ce7e5474955440a60fb1fd6d0196657fdb'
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
prefix='from multidict import MultiDict as M\n'
fixtures=[prefix+'import multidict as md\nfrom heapq import heappush\ndef key(s: str)->str:\n    print("key",s)\n    return s\ndef val(n: int)->int:\n    print("val",n)\n    return n\na=md.MultiDict([(key("x"),val(1)),[key("y"),val(2)],(key("x"),val(3))])\nalias=a\na=M()\nr=alias.getall(key("x"))\nheappush(r,0)\nprint(r, alias.getall("x"),alias.getall("y"),len(alias),len(a),bool(alias),bool(a))\nprint(M([("x",1),("X",2),("x",3)]).getall("x"))\n']
fixtures += [prefix+"""a=M([("a",1),("A",2),("a",3),("a",4),("",-3),("\\x00",0),("🏴",-170141183460469231731687303715884105728)])
old=a
a=M((("🏴",170141183460469231731687303715884105727),))
print(a.getall("🏴"),old.getall("🏴"),old.getall(""),old.getall("\\x00"),len(old),len(a),old.getall("a"),old.getall("A"))
print(bool(M()), len(M([])), bool(M(())))
""",
prefix+"""m=M([("x",+3),["x",-4],("y",5)])
a=m.getall("x")
b=m.getall("x")
print(a,b,len(m),a[0],a[-1],len(a))
for i in range(len(a)):
    print(a[i])
if m:
    print("nonempty")
print(M((("z",9),)).getall("z"))
""",
prefix+f'm=M([({("😃"*1024)!r},-1)])\nprint(m.getall({("😃"*1024)!r}))\n']
pairs='['+','.join('('+repr("x" if i%2 else "y")+','+str(i)+')' for i in range(4096))+']'
fixtures.append(prefix+'m=M('+pairs+')\nx=m.getall("x")\nprint(len(m),len(x),x[0],x[-1])\n')
rng=random.Random(104);operations=0
for seq in range(4):
    code=[prefix];keys=set();entries=[]
    for j in range(150):
        k=f'key{rng.randrange(80)}\u05d0'
        v=rng.randint(-(1<<127),(1<<127)-1)
        entries.append(f'({k!r},{v!r})');keys.add(k)
        operations+=1
    code.append('m=M(['+','.join(entries)+'])\nold=m\nm=M()\n')
    for j in range(60):
        k=rng.choice(sorted(keys))
        code.append(f'print(old.getall({k!r}),len(old))\n')
        operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'M(1)','M(True)','M(None)','M({"a":1})','M([(1,2)])','M([("a","b")])','M([("a",True)])',
    'M(a=1)','M([("a",)])','M([("a",1,2)])','M([],[])','M(**{"a":1})','M([*[]])','M([("a",*[])])',
    'm=M();m["a"]=1','m=M();del m["a"]','m=M();m.clear()','m=M();m.add("a",2)',
    'm=M();print(m==m)','m=M();print(m is m)','m=M();print("a" in m)',
    'm=M();print(m)','m=M();print(str(m))','m=M();print(f"{m}")','m=M();print(m["a"])',
    'm=M();print(m[:1])','m=M();\nfor v in m:\n    print(v)','from multidict import CIMultiDict',
    'from multidict import *','from multidict import MultiDict as print','__builtins__=M()',
    'M([("a",open("MUST_NOT_EXIST","w"))])','m=M();m.getall("a",[])','m=M();m.getall()',
    'm=M();m.getall(1)','m=M();m.getall(key="a")','m=M();m.getall("a",default=[])',
)]
bad.append(prefix+'M(['+','.join(['("a",1)']*4097)+'])\n')
errors=[(prefix+'m=M([("a",1)])\nprint(m.getall("x"))\n','KeyError: missing MultiDict key',3,'KeyError'),
        (prefix+'m=M([('+repr("x"*4097)+',1)])\n','MultiDict: key exceeds subset limit',2,None),
        (prefix+'m=M([('+repr("😃"*1025)+',1)])\n','MultiDict: key exceeds subset limit',2,None),
        (prefix+'m=M()\nprint(m.getall('+repr("x"*4097)+'))\n','MultiDict: key exceeds subset limit',3,None),
        (prefix+'m=M([('+repr("x"*4097)+',1),('+repr("x"*4097)+',2)])\n','MultiDict: key exceeds subset limit',2,None)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='multidict-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import multidict,importlib.metadata; assert importlib.metadata.version("multidict")=="7.3.0"; assert ".whl" in multidict.__file__'],root,ref))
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
    for i,(source,used) in enumerate((('print(1)',False),('import multidict\nprint(1)',False),(prefix+'print(len(M()))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_multidict {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random input pairs and queries',operations)
