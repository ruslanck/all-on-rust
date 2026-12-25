"""Pinned pure wheel oracle, comparing actual Rust debug and optimized binaries."""
import argparse
import hashlib
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

WHEEL_SHA='41942cbce440211bbcf2487ccdc356964ad674f95a01068b8a0dd7a1d1fed036'
PREFIX='''import boltons.iterutils
import boltons.iterutils as B
from boltons import iterutils as U
from boltons.iterutils import chunked as C
from heapq import heappush, heappop
'''


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');opt=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';wheel=opt.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==WHEEL_SHA and wheel.name=='boltons-26.2.0-py3-none-any.whl';rustc=pathlib.Path(shutil.which(opt.rustc)).resolve();converter=opt.converter.resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(wheel),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
 source=PREFIX+'''def seen(n: int) -> int:
    print(n)
    return n
for g in C([seen(1), seen(2), seen(3)], seen(2)):
    print(g)
old=[99]
for g in B.chunked((1,2,3),2):
    alias=g
    heappush(alias,-1)
    print(old,g,alias)
    old=g
for g in U.chunked([],1):
    print('must not run')
for g in boltons.iterutils.chunked((3,4,5),4096):
    print(g)
src=[2,3,4,5,6]
src_alias=src
for g in C(src,heappop(src_alias)):
    heappush(src_alias,-1)
    print(g,src)
print(src_alias)
for g in C(src_alias,2):
    print(g)
    break
print(g)
for g in C([1,2,3,4],1):
    if g[0]==2:
        continue
    print(g)
if False:
    for g in C([1],0):
        print(g)
'''
 sources=[source]
 source=PREFIX
 rng=random.Random(127)
 for i in range(600):
  vals=[rng.choice((-1,0,1,-(1<<127),(1<<127)-1,rng.randrange(-1000,1000))) for j in range(rng.randrange(24))];size=rng.choice((1,2,3,4096,rng.randrange(1,80)))
  form=rng.choice(('C','B.chunked','U.chunked','boltons.iterutils.chunked'))
  if i%4==0:
   source+=f'src={vals!r}\nfor g in {form}(src,{size}):\n    print(g)\n'
  else:
   src=repr(tuple(vals) if i%3==0 else vals);source+=f'for g in {form}({src},{size}):\n    print(g)\n'
  if i%50==49:
   sources.append(source);source=PREFIX
 sources.append(PREFIX+'for g in C(['+','.join(['1']*4096)+'],4096):\n    print(len(g))\n')
 runs=stdout=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-boltons-') as tmp:
  d=pathlib.Path(tmp);path=d/'test.py';rs=d/'test.rs'
  binaries=[d/'debug',d/'optimized']
  for fixture in sources:
   path.write_text(fixture);t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,t.stderr
   ref=run([sys.executable,'-S',path],d,python_env);assert ref.returncode==0,ref.stderr
   for exe,flags in zip(binaries,([],['-O'])):
    c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
    got=run([exe],d);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(got.stderr,ref.stderr);runs+=1;stdout+=len(got.stdout)
  bad=['C([1],2)','x=C([1],2)','print(C([1],2))','for g in C([1]):\n    print(g)','for g in C([1],2,1):\n    print(g)', 'for g in C(src=[1],size=2):\n    print(g)','for g in C([1],size=2):\n    print(g)','for g in C([1],2,fill=0):\n    print(g)','for g in C([1],2,count=2):\n    print(g)','for g in C([1],2,**{}):\n    print(g)','for g in C(*([1],2)):\n    print(g)','for g in C([True],1):\n    print(g)','for g in C([1],True):\n    print(g)','for g in C([1],1.0):\n    print(g)','for g in C([1],"1"):\n    print(g)','for g in C([1],None):\n    print(g)','for g in C("abc",2):\n    print(g)','for g in C(b"abc",2):\n    print(g)','for g in C(range(10),2):\n    print(g)','for g in C(open("MUST_NOT_EXIST","w"),2):\n    print(g)','for g in C((1,*[2]),2):\n    print(g)','for g in C([1,[2]],2):\n    print(g)','for g in C([1]*2,2):\n    print(g)','s="abc"\nfor g in C(s,2):\n    print(g)','from boltons.iterutils import chunked_iter','from boltons.iterutils import *','from boltons import other','from boltons import chunked','import boltons','import boltons.iterutils as print','from boltons.iterutils import chunked as __builtins__','C=1','B=1','for x in B.chunked_iter([1],1):\n    print(x)','for g in C(['+','.join(['1']*4097)+'],2):\n    print(g)']
  for text in bad:
   path.write_text(PREFIX+text+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d);assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(text[:100],tr.stderr);atomic+=1
  for text,token in [('for g in C([],0):\n    print(g)',b'ValueError: expected a positive integer chunk size'),('for g in C([1],-1):\n    print(g)',b'ValueError: expected a positive integer chunk size'),('for g in C([1],4097):\n    print(g)',b'size exceeds subset limit 4096'),('a=[]\nfor i in range(4097):\n    heappush(a,i)\nfor g in C(a,1):\n    print(g)',b'source exceeds subset limit 4096')]:
   path.write_text(PREFIX+text+'\n');t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,t.stderr
   for exe,flags in zip(binaries,([],['-O'])):
    c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr;got=run([exe],d);assert got.returncode!=0 and not got.stdout and token in got.stderr,got.stderr;runtime+=1
   if token.startswith(b'ValueError'):
    ref=run([sys.executable,'-S',path],d,python_env);assert ref.returncode!=0 and token in ref.stderr and not ref.stdout,ref.stderr
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import boltons.iterutils\n','import boltons.iterutils as B\n','from boltons import iterutils as U\n','from boltons.iterutils import chunked as C\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_boltons' not in got.stdout;unused+=1
 print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),'600 randomized actual groups, eager source mutation/order/aliases, debug and optimized exact')

if __name__=='__main__':main()
