#!/usr/bin/env python3
"""Compare bounded ASCII HTTP(S) yarl URL adapter against installed yarl 1.25.1."""
import argparse, importlib.metadata, os, random, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py')
p.add_argument('--rustc',default='rustc')
args=p.parse_args(); converter=args.converter.resolve()
assert sys.version_info[:3]==(3,12,16)
assert importlib.metadata.version('yarl')=='1.25.1'
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
native=env|{'PATH':''}
def run(cmd,cwd,environ=env):
    return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
def ok(x):
    assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
    return x
prefix='from yarl import URL as U\n'
fixtures=[
prefix+"""import yarl as y
def key(s: str)->str:
    print("key",s)
    return s
u=U(key("http://x.test/a+b/%2f?q=a+b&q=%2B&x&=v&&"))
q=u.query
old=q
u=y.URL("https://x.test?")
q=u.query
v=old.getall(key("q"))
print(v,v[0],v[-1],len(v),bool(v),v==old.getall("q"))
print(old["q"],old[""],old["x"],len(old),bool(old),len(q),bool(q),u.path)
print(U("http://x.test/%25%3F").path)
""",
prefix+"""u=U("https://ExAMPLe.test/a//b%5C%20%23?x=&x=1&x&x=%27&x=%22&x=%5C&x=%27%22&=b&a==c&%26%3D=Y")
q=u.query
print(u.path,bool(u),len(q),bool(q),q.getall("x"),q.getall("x")[-1],q[""],q["a"],q["&="])
print(q.getall("x")!=q.getall("a"))
print(U("http://abc").path,len(U("http://abc?&&").query))
""",
prefix+"""u=U("http://x.test/?A=1&a=2&A=3")
q=u.query
v=q.getall("A")
u=U("http://y.test/new")
print(u.path,len(u.query),bool(u.query),q["a"])
for i in range(len(v)):
    print(v[i])
if q:
    print("nonempty")
print(U("http://x.test/?x=%2520").query["x"])
""",
]
source="http://x.test/?x="+("v"*(4096-len("http://x.test/?x=")))
fixtures.append(prefix+"u=U("+repr(source)+")\nprint(len(u.query),len(u.query['x']))\n")
fixtures.append(prefix+''.join(f'print(U("http://x.test/a%{b:02X}z?q=a%{b:02x}z").path,U("https://x.test/?q=%{b:02x}").query["q"])\n' for b in range(32,127)))
rng=random.Random(105);operations=0
for seq in range(4):
    code=[prefix]
    for j in range(120):
        key="k"+str(rng.randrange(9))
        val="".join("%"+f"{rng.randrange(32,127):02X}" for _ in range(rng.randrange(0,8)))
        val2="".join("%"+f"{rng.randrange(32,127):02x}" for _ in range(rng.randrange(0,8)))
        path="/a"+val+"b"
        u=f"https://example.test{path}?{key}={val}&{key}={val2}&other="
        code.append(f'u=U({u!r})\nprint(u.path,u.query[{key!r}],u.query.getall({key!r}),len(u.query))\n')
        operations+=1
    fixtures.append(''.join(code))
bad=[prefix+x+'\n' for x in (
    'U()', 'U(1)', 'U(True)', 'U(None)', 'U("http://x.test", encoded=True)',
    'U(val="http://x.test")','U("http://x.test","x")','U(*[])','U(**{})',
    'u=U("http://x.test");print(u)','u=U("http://x.test");print(u.query)',
    'u=U("http://x.test");print(u.host)','u=U("http://x.test");print(u==u)',
    'u=U("http://x.test");print(u is u)','u=U("http://x.test");u.path="/"',
    'u=U("http://x.test");u.query["x"]="y"', 'u=U("http://x.test");u.query.getall("x",[])',
    'u=U("http://x.test");u.query.getall(key="x")', 'u=U("http://x.test");u.query.getall()',
    'u=U("http://x.test");u.query.getall(1)','u=U("http://x.test");print(u.query[1])',
    'u=U("http://x.test");print("x" in u.query)','u=U("http://x.test");print(u.query.getall("x")[:1])',
    'u=U("http://x.test");print(u.query.getall("x") is u.query.getall("x"))',
    'u=U("http://x.test");u.query.getall("x")[0]="z"','u=U("http://x.test");u.query.getall("x").append("z")',
    'from yarl import *','from yarl import URL as print','__builtins__=U("http://x.test")',
    'U(open("MUST_NOT_EXIST","w"))',
)]
errors=[(prefix+f'print(U({u!r}).path)\n','yarl URL: outside',2,None) for u in (
    '', 'http://', 'ftp://x.test','HTTP://x.test','http://x.test:80','http://u@x.test','http://127.0.0.1',
    'http://x.test.', 'http://-x.test','http://x-.test','http://x..test',
    'http://x.test/#a','http://x.test/a b','http://x.test/%','http://x.test/%GG',
    'http://x.test/%00','http://x.test/%7F','http://x.test/%E2%82%AC','http://x.test/é',
    'http://x.test/a/../b','http://x.test/%2E/a','http://x.test/a%2F..%2Fb','http://x.test/?x=%ZZ',
    'http://x.test/'+('a'*4096),
)]
errors += [(prefix+'print(U("http://x.test").query["x"])\n','KeyError: missing yarl query key',2,'KeyError'),
           (prefix+'print(U("http://x.test").query.getall("x"))\n','KeyError: missing yarl query key',2,'KeyError'),
           (prefix+'print(U("http://x.test?x=1").query.getall("x")[1])\n','IndexError: list index out of range',2,'IndexError'),
           (prefix+'print(U("http://x.test?x=1").query.getall("x")[-2])\n','IndexError: list index out of range',2,'IndexError'),
           (prefix+'print(U("http://x.test").query['+repr('x'*4097)+'])\n','yarl query key exceeds subset limit',2,None)]
counts={'runs':0,'stdout':0,'atomic':0,'runtime':0,'unused':0}
with tempfile.TemporaryDirectory(prefix='yarl-verify-') as tmp:
    root=Path(tmp)
    ok(run([sys.executable,'-c','import yarl,importlib.metadata; assert importlib.metadata.version("yarl")=="1.25.1"'],root))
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
            want=run([sys.executable,path],d);assert want.returncode!=0 and error.encode() in want.stderr,want
        path.unlink()
        for mode,flags in [('debug',[]),('optimized',['-O'])]:
            exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native)
            assert got.returncode!=0 and token.encode() in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr,(source[:100],got.stderr)
            counts['runtime']+=1
    for i,(source,used) in enumerate((('print(1)',False),('import yarl\nprint(1)',False),(prefix+'print(U("http://x.test").path)',True))):
        d,path=paths('unused'+str(i),source);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_yarl {' in got.stdout)==used
        counts['unused']+=1
print(counts,'random URL fixtures',operations)
