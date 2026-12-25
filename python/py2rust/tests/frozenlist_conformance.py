#!/usr/bin/env python3
"""Bounded FrozenList parity against official pure frozenlist 1.8.0 wheel."""
import argparse, csv, hashlib, os, random, subprocess, sys, tempfile
from pathlib import Path
PREFIX='from frozenlist import FrozenList as F\nimport frozenlist as M\nfrom heapq import heappush\n'
SHA='0c18a16eab41e82c295618a77502e17b195883241c563b00f0aa5106fc4eaa0d'

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference-wheel',required=True,type=Path);p.add_argument('--converter',type=Path,default=Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');args=p.parse_args()
 wheel=args.reference_wheel.resolve();c=args.converter.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==SHA;assert sys.version_info[:3]==(3,12,16)
 env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE','FROZENLIST_NO_EXTENSIONS')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf8',LC_ALL='C')
 ref=env|{'PYTHONPATH':str(wheel),'FROZENLIST_NO_EXTENSIONS':'1'};native=env|{'PATH':''}
 def run(cmd,d,e=env):return subprocess.run([str(x) for x in cmd],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
 def ok(x):assert x.returncode==0,(x.returncode,x.stdout,x.stderr);return x
 counts=dict(runs=0,stdout=0,atomic=0,runtime=0,unused=0)
 with tempfile.TemporaryDirectory(prefix='frozenlist-verify-') as tmp:
  d=Path(tmp);path=d/'test.py';rs=d/'test.rs';exe=d/'test'
  ok(run([sys.executable,'-c','import frozenlist; assert frozenlist.__version__=="1.8.0" and frozenlist.PyFrozenList is frozenlist.FrozenList'],d,ref))
  def both(source,token=None,ref_error=None):
   path.write_text(PREFIX+source);ok(run([sys.executable,c,path,'-o',rs],d));assert b'mod py_frozenlist' in rs.read_bytes()
   want=run([sys.executable,path],d,ref)
   if ref_error is not None:assert want.returncode!=0 and ref_error in want.stderr,(source,want.stderr)
   else:ok(want);assert not want.stderr
   path.unlink()
   for flags in ([],['-O']):
    ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,native);counts['runs']+=1
    if token is not None:
     assert got.returncode!=0 and token in got.stderr and b'test.py:' in got.stderr,(source[:100],got.stderr);counts['runtime']+=1
    else:ok(got);assert not got.stderr
    if token is None or ref_error is not None:assert got.stdout==want.stdout,(source[:100],got.stdout,want.stdout)
    counts['stdout']+=len(got.stdout)
  both('''def val(n: int)->int:
    print("seen", n)
    return n
src=[val(3),val(1)]
a=F(items=src)
b=a
heappush(src,0)
print(src,a,b,a.frozen,bool(a),len(b))
print(a.append(val(7)),b[-1],len(a))
print(b.freeze(),a.frozen,a,b.freeze())
a=F((3, -2, 1))
print(a,b, str(a),f'a={a}',not F([]))
print(M.FrozenList().freeze(),F((1,2)).append(3),F().frozen)
print(False and bool(a.append(1//0)), True or bool(b.append(1)))
''')
  both('''a=F()
for i in range(4096):
    a.append(i-2048)
print(a[0],a[-1],len(a),a.frozen)
a.freeze()
print(a.frozen,a[-4096],a[4095],bool(a))
''')
  both('''a=F([-170141183460469231731687303715884105728,170141183460469231731687303715884105727])
print(a,a[0],a[-1],a.freeze(),a)
''')
  both('x=F(['+','.join(str(i) for i in range(4096))+'])\nprint(len(x),x[-1],x[0])\n')
  rng=random.Random(132);steps=0
  for _ in range(10):
   size=rng.randrange(9);values=[rng.randrange(-5,6) for i in range(size)];code=[f'a=F({values!r})\nb=a\n']
   for i in range(40):
    k=rng.randrange(4)
    if k==0 or not size:
     value=rng.choice([rng.randrange(-1000,1001),-(1<<127),(1<<127)-1]);code.append(f'b.append({value})\n');size+=1
    elif k==1:code.append(f'print(a[{rng.randrange(-size,size)}],b.frozen)\n')
    elif k==2:code.append('print(len(a),bool(b))\n')
    else:code.append('print(a,b)\n')
    steps+=1
   code.append('a.freeze()\nprint(b,b.frozen,len(a),a[-1])\n');both(''.join(code))
  bad=['F(1)','F(True)','F(None)','F([True])','F(["x"])','F([1.0])','F([1], [2])','F(*[[1]])','F(other=[])','F(**{"items":[]})','F(open("MUST_NOT_EXIST","w"))','F([*[]])','F([0] if True else [1])','F(F())',
       'a=F();a.freeze(1)','a=F();a.freeze(x=1)','a=F();a.append()','a=F();a.append(True)','a=F();a.append(1.0)','a=F();a.append("x")','a=F();a.append(value=2)','a=F();a.append(*[1])','a=F();a.append(1,2)','a=F();a.append(open("MUST_NOT_EXIST","w"))','a=F();a.clear()','a=F();a.insert(0,1)','a=F();a.pop()','a=F();a.extend([1])','a=F();a.remove(1)','a=F();a.reverse()','a=F();print(a==a)','a=F();print(a is a)','a=F();print(1 in a)','a=F();print(a[True])','a=F();print(a[:1])','a=F();a[0]=1','a=F();del a[0]','a=F();a.frozen=False','a=F();print(a._items)','a=F();print(a.freeze)','a=F();print(a.append)','a=F();forbidden=a.append','a=F();\nfor v in a:\n    print(v)', 'a=F();(a if True else F()).freeze()', 'from frozenlist import PyFrozenList','from frozenlist import *','from frozenlist import FrozenList as print','from frozenlist import FrozenList as __builtins__','F=3','__annotations__=F()','F(['+','.join(['1']*4097)+'])']
  for source in bad:
   path.write_text(PREFIX+source+'\n');rs.write_bytes(b'old')
   fresh=d/'new.rs';fresh.unlink(missing_ok=True)
   for flags in ([],['-o',fresh],['-o',rs]):
    tr=run([sys.executable,c,path,*flags],d);assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not fresh.exists() and not (d/'MUST_NOT_EXIST').exists(),(source[:100],tr.stderr);counts['atomic']+=1
  for source,token,oracle in [
   ('a=F([1]);a.freeze();a.append(2)\n',b'RuntimeError: Cannot modify frozen list.',b'RuntimeError: Cannot modify frozen list.'),
   ('def val(n:int)->int:\n    print("arg",n)\n    return n\na=F();b=a;b.freeze();a.append(val(3))\n',b'RuntimeError: Cannot modify frozen list.',b'RuntimeError: Cannot modify frozen list.'),
   ('a=F();a.freeze();a.append(1//0)\n',b'division by zero',b'ZeroDivisionError'),
   ('a=F();print(a[0])\n',b'IndexError: list index out of range',b'IndexError: list index out of range'),
   ('print(F([2])[-2])\n',b'IndexError: list index out of range',b'IndexError: list index out of range'),
   ('print(F([2])[170141183460469231731687303715884105727])\n',b'IndexError: cannot fit',b'IndexError: cannot fit'),
   ('print(F([2])[-170141183460469231731687303715884105728])\n',b'IndexError: cannot fit',b'IndexError: cannot fit'),
   ('a=F()\nfor i in range(4097):\n    a.append(i)\n',b'length exceeds subset limit 4096',None),
   ('a=[]\nfor i in range(4097):\n    heappush(a,i)\nprint(F(a))\n',b'length exceeds subset limit 4096',None),
   ('a=F()\nfor i in range(4096):\n    a.append(i)\na.freeze()\na.append(1)\n',b'RuntimeError: Cannot modify frozen list.',b'RuntimeError: Cannot modify frozen list.')]:both(source,token,oracle)
  path.write_text('print(1)\n');plain=ok(run([sys.executable,c,path],d))
  for imp in ('import frozenlist\n','import frozenlist as M\n','from frozenlist import FrozenList\n','from frozenlist import FrozenList as F\n'):
   path.write_text(imp+'print(1)\n');got=ok(run([sys.executable,c,path],d));assert plain.stdout==got.stdout and b'mod py_frozenlist' not in got.stdout;counts['unused']+=1
 print(counts,steps,'randomized operations; exact CPython stdout and error class/message on actual standalone Rust debug/optimized')

if __name__=='__main__':main()
