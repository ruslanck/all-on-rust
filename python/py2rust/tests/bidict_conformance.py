#!/usr/bin/env python3
"""Compare bounded read-only bidict against verified bidict 0.24.1."""
import argparse, hashlib, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
p.add_argument('--reference-wheel',required=True,type=Path)
args=p.parse_args(); converter=args.converter.resolve();wheel=args.reference_wheel.resolve()
assert hashlib.sha256(wheel.read_bytes()).hexdigest()=='fd3eaa737917d8a14f4baa391670c433c4e3f6f5fd2cd99d4bf436437f432364'
assert sys.version_info[:3]==(3,12,16)
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
ref=env|{'PYTHONPATH':str(wheel)};native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='from bidict import bidict as B\n'
fixtures=[prefix+'''import bidict as M
def val(s: str) -> str:
    print("value",s)
    return s
a=B({val("x"):val("a"),val("y"):val("a"),val("x"):val("c")})
b=a.inverse
print(b["c"],b["a"],a["x"],len(a),bool(b))
c=b.inverse
a=M.bidict()
print(len(a),bool(a),c["x"],b["a"],B({"": "😃"}).inverse["😃"])
''',prefix+'''m=B({"a":"b","b":"a","":"空","\x00":"x", "🏴":"тест","a'b":"x\n"})
print(m["a"],m["b"],m.inverse["空"],m.inverse["x"],m.inverse["тест"],m.inverse["x\n"])
print(m[""],m.inverse["a"],len(m))
'''.replace('\x00','\\x00').replace('x\n','x\\n'),prefix+'''m=B({"a":"first","a":"same","b":"first"})
print(m["a"],m["b"],m.inverse["same"],m.inverse["first"])
m=B()
print(len(m),bool(m.inverse),len(m.inverse.inverse))
''',prefix+f'm=B({{"{("😃"*1024)}":"{("x"*4096)}"}})\nprint(len(m["{("😃"*1024)}"]),len(m.inverse["{("x"*4096)}"]))\n',
          prefix+'m=B({'+','.join(repr("k"+str(i))+":"+repr("v"+str(i)) for i in range(4096))+'})\nprint(len(m),m["k4095"],m.inverse["v0"])\n']
# Reproducible synthetic programs with key overwrites and inverse lookups.
rng=random.Random(101);operations=0
for seq in range(4):
    code=[prefix];items={};entries=[]
    for j in range(150):
        k=f'key{rng.randrange(80)}\u05d0'
        v=f'value{seq}_{j}\u044f'
        entries.append(f'{k!r}:{v!r}');items[k]=v
        operations+=1
    code.append('m=B({'+','.join(entries)+'})\n')
    code.append('inv=m.inverse\ncopy=inv.inverse\n')
    for k,v in items.items():
        code.append(f'print(inv[{v!r}],copy[{k!r}],m[{k!r}])\n')
    code.append('print(len(m),bool(inv),bool(copy))\n')
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'B(1)','B(True)','B(None)','B({1:"a"})','B({"a":1})','B({"a":True})',
    'B(x="a")','B([("a","b")])','B({}, {})','B(**{"a":"b"})','B({**{}})',
    'm=B();m["a"]="b"','m=B();del m["a"]','m=B();m.clear()','m=B();print(m.inv)',
    'm=B();print(m==m)','m=B();print(m is m)','m=B();print("a" in m)',
    'm=B();print(m)','m=B();print(str(m))','m=B();print(f"{m}")','m=B();print(m[0])',
    'm=B();print(m[:1])','m=B();\nfor v in m:\n    print(v)','from bidict import frozenbidict',
    'from bidict import *','from bidict import bidict as print','__builtins__=B()',
    'B({"a":open("MUST_NOT_EXIST","w")})',
)]
bad.append(prefix+'B({'+','.join(['"a":"b"']*4097)+'})\n')
errors=[(prefix+'m=B({"a":"x","b":"x"})\n','ValueDuplicationError: duplicate bidict value',2,'ValueDuplicationError'),
        (prefix+'m=B({"a":"b"})\nprint(m["x"])\n','KeyError: missing bidict key',3,'KeyError'),
        (prefix+'m=B({"a":"b"}).inverse\nprint(m["a"])\n','KeyError: missing bidict key',3,'KeyError'),
        (prefix+'m=B({"a":'+repr("x"*4097)+'})\n','bidict: string exceeds subset limit',2,None),
        (prefix+'m=B({'+repr("😃"*1025)+':"x"})\n','bidict: string exceeds subset limit',2,None),
        (prefix+'m=B()\nprint(m['+repr("x"*4097)+'])\n','bidict: string exceeds subset limit',3,None)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='bidict-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','from importlib.metadata import version; assert version("bidict")=="0.24.1"'],root,ref))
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
    for i,(source,used) in enumerate((('print(1)',False),('import bidict\nprint(1)',False),(prefix+'print(len(B()))',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_bidict {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random input pairs',operations)
