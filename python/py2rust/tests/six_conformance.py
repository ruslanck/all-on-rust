"""Pinned six 1.17.0 reference-only comparison with actual Rust debug and optimized binaries."""
import argparse, hashlib, os, pathlib, random, shutil, subprocess, sys, tempfile

WHEEL_SHA="4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274"
PREFIX='''import six
import six as S
from six import iteritems as I
from six import string_types as T
'''
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';w=o.reference.resolve();assert hashlib.sha256(w.read_bytes()).hexdigest()==WHEEL_SHA and w.name=='six-1.17.0-py2.py3-none-any.whl'
 c=o.converter.resolve();r=pathlib.Path(shutil.which(o.rustc)).resolve();native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(w),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=stdout=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-six-') as tmp:
  d=pathlib.Path(tmp);path=d/'test.py';rs=d/'test.rs'
  def both(src,expect_error=None,reference_error=None):
   nonlocal runs,stdout,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,c,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   ref=run([sys.executable,'-S',path],d,python_env) if expect_error is None or reference_error else None
   if expect_error is None:assert ref.returncode==0,ref.stderr
   elif reference_error:assert ref.returncode!=0 and reference_error in ref.stderr,ref.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([r,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if expect_error is None:
     assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(src[:100],got.stderr,ref.stderr);runs+=1;stdout+=len(got.stdout)
    else:
     assert got.returncode!=0 and expect_error in got.stderr,got.stderr
     if reference_error:assert got.stdout==ref.stdout,(got.stdout,ref.stdout)
     else:assert not got.stdout,got.stdout
     runtime+=1
  both('''def key(x: int) -> str:
    print("key",x)
    return str(x)
def val(x: int) -> int:
    print("val",x)
    return x
k="old"
v=99
for [k,v] in I({key(1):val(10),key(2):val(20),key(1):val(30),"🌎":val(40),"\x00":val(50)}):
    print(k,v)
print(k,v)
for k,v in S.iteritems({}):
    print("bad")
print(k,v)
for k,v in six.iteritems({"a":2,"b":3,"c":4}):
    print(k,v)
    if v==2:
        continue
    break
print(k,v)
for k,v in I({"x":1,"y":2}):
    for key2,val2 in S.iteritems({"z":v}):
        print(k,key2,v,val2)
print(isinstance("a", T), isinstance(7,S.string_types), isinstance(b"a",T), isinstance(None,T), isinstance(1j,T), isinstance(1.0,T), isinstance(False,T))
print(isinstance(isinstance(str(val(2)),T),T),False and isinstance(val(3),T),isinstance(val(4),T))
if False:
    for k,v in I({"a":1//0}):
        print("bad")
'''.replace('\x00','\\x00'))
  rng=random.Random(130);keys=['','\x00','\n','\r','\x1b','a','A','я','é','e\u0301','☀️','😄','"','\\',"'",'0']
  for batch in range(12):
   src=''
   for i in range(40):
    pairs=[(rng.choice(keys),rng.choice((-(1<<127),(1<<127)-1,0,1,-1,rng.randrange(-100000,100000)))) for j in range(rng.randrange(24))]
    literal='{'+','.join(f'{key!r}:{val!r}' for key,val in pairs)+'}'
    fn=rng.choice(('I','S.iteritems','six.iteritems'))
    src+=f'for k,v in {fn}({literal}):\n    print(len(k),k,v)\n'
   both(src)
  both(f'for k,v in I({{{("Я"*2048)!r}:1,{("🙂"*1024)!r}:2}}):\n    print(len(k),v)\n')
  both("n=0\nfor k,v in I({"+','.join(f'"{i}":{i}' for i in range(4096))+"}):\n    n+=1\nprint(n,k,v)\n")
  for source,token,ref in [
    ('for k,v in I({'+repr('я'*2049)+':2}):\n    print(k)\n',b'key exceeds 4096 UTF-8 bytes',None),
    ('print(isinstance(1//0,T))\n',b'division by zero',b'ZeroDivisionError'),
    ('for k,v in I({"a":1//0}):\n    print(k)\n',b'division by zero',b'ZeroDivisionError'),
    ('for k,v in I({}):\n    print(k)\nprint(k)\n',b'is not initialized',b'NameError'),
  ]:
   both(source,token,ref)
  bad=['v=I({"a":1})','print(I({"a":1}))','for k in I({"a":1}):\n    print(k)',
       'for k,k in I({}):\n    print(k)','for k,v,w in I({}):\n    print(k)',
       'for k,*v in I({}):\n    print(k)','for k,v in I():\n    print(k)','for k,v in I({},{}):\n    print(k)',
       'for k,v in I(d={}):\n    print(k)','for k,v in I(*[{}]):\n    print(k)','for k,v in I({**{}}):\n    print(k)',
       'for k,v in I({1:2}):\n    print(k)','for k,v in I({"a":True}):\n    print(k)','for k,v in I({"a":"b"}):\n    print(k)',
       'for k,v in I([1]):\n    print(k)','for k,v in I(open("MUST_NOT_EXIST","w")):\n    print(k)',
       'for k,v in I({}):\n    pass\nelse:\n    pass','for k,v in I({'+','.join(['"a":1']*4097)+'}):\n    print(k)',
       'print(T)','print(S.string_types)','x=T','T()','print(isinstance([1],T))','print(isinstance(1,T,T))',
       'print(isinstance(1,classinfo=T))','print(isinstance(*[1],T))','print(isinstance(1,(T,)))',
       'from six import *','from six import PY3','from six.moves import range','import six as print','from six import string_types as __builtins__',
       'T=1','I=1','S=1','isinstance=1\nprint(isinstance("a",T))','__builtins__=1\nprint(isinstance("a",T))', 'for __annotations__,v in I({"a":2}):\n    pass\nx:int=1']
  for text in bad:
   path.write_text(PREFIX+text+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,c,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(text[:100],tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,c,path],d)
  for imp in ('import six\n','import six as S\n','from six import iteritems as I\n','from six import string_types as T\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,c,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_six' not in got.stdout;unused+=1
 print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),'480 randomized dict displays, exact CPython output from real Rust debug/optimized')

if __name__=='__main__':main()
