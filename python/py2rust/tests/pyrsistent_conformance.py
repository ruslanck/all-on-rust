"""Pinned pyrsistent 0.20.0 pure-wheel comparisons, actual Rust debug and optimized binaries."""
import argparse, hashlib, os, pathlib, random, shutil, subprocess, sys, tempfile

WHEEL_SHA="c55acc4733aad6560a7f5f818466631f07efc001fd023f34a6c203f8b6df0f0b"
PREFIX='import pyrsistent\nimport pyrsistent as M\nfrom pyrsistent import pvector as P\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';w=o.reference.resolve();assert hashlib.sha256(w.read_bytes()).hexdigest()==WHEEL_SHA and w.name=='pyrsistent-0.20.0-py3-none-any.whl'
 c=o.converter.resolve();r=pathlib.Path(shutil.which(o.rustc)).resolve();native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(w),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=stdout=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-pyrsistent-') as tmp:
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
  both("""def val(n: int) -> int:
    print("value",n)
    return n
a=P([val(1),val(2)])
b=a
c=a.append(val(3)).append(4)
print(a,b,c,len(c),c[-1],str(c),f"{c}")
a=c.append(5)
print(a,b,c)
print(M.pvector(),bool(M.pvector()),bool(P((1,))))
print(False and bool(P([1//0])))
print(True or bool(P([1//0])))
if False:
    print(P([1//0]))
x=P()
if x:
    print("bad")
else:
    print("empty")
x=x.append(2)
if x:
    print("nonempty")
print(pyrsistent.pvector([7]))
""")
  rng=random.Random(131)
  for batch in range(10):
   src=''
   for i in range(40):
    values=[rng.choice((-(1<<127),(1<<127)-1,0,1,-1,rng.randrange(-100000,100000))) for j in range(rng.randrange(32))]
    fn=rng.choice(('P','M.pvector','pyrsistent.pvector'))
    literal=repr(values) if i%2 else repr(tuple(values))
    v=rng.randint(-500,500)
    src+=f'x={fn}({literal})\ny=x\nz=x.append({v})\nprint(x,y,z,len(z),bool(x),z[-1],z[0])\n'
    if values:
     k=rng.randrange(-len(values),len(values))
     src+=f'print(x[{k}])\n'
   both(src)
  both('x=P()\nfor i in range(4096):\n    x=x.append(i)\nprint(len(x),x[0],x[-1],x[31],x[32],x[1023],x[1024])\n')
  both('x=P(['+','.join(str(i) for i in range(4096))+'])\nprint(len(x),x[-1],x[0])\n')
  for source,token,ref in [
    ('print(P()[0])\n',b'IndexError: Index out of range: 0',b'IndexError: Index out of range: 0'),
    ('print(P([1])[-2])\n',b'IndexError: Index out of range: -1',b'IndexError: Index out of range: -1'),
    ('print(P([1])['+str((1<<127)-1)+'])\n',b'IndexError: Index out of range: 170141183460469231731687303715884105727',b'IndexError: Index out of range: 170141183460469231731687303715884105727'),
    ('print(P([1])['+str(-(1<<127))+'])\n',b'IndexError: Index out of range: -170141183460469231731687303715884105727',b'IndexError: Index out of range: -170141183460469231731687303715884105727'),
    ('print(P([1]).append(1//0))\n',b'division by zero',b'ZeroDivisionError'),
    ('x=P()\nfor i in range(4097):\n    x=x.append(i)\n',b'length exceeds subset limit 4096',None),
  ]:both(source,token,ref)
  bad=['P(True)','P([True])','P([1.0])','P([1, "x"])','P([1],2)','P(iterable=[1])',
       'a=[1];x=P(a)','P(*[[1]])','P(**{"iterable":[1]})','P([*[1]])',
       'P([1]).append(True)','P().append()','P().append(1,2)','P().append(value=1)',
       'P([1]).set(0,2)','P([1]).extend([2])','P([1]).append(*[2])',
       'print(P([1])[:1])','print(P([1])[True])','print(P([1])==P([1]))',
       'print(P([1]) is P([1]))','print(1 in P([1]))','x=P([1]);x[0]=2',
       'for x in P([1]):\n    print(x)','x=P([1]);print(x.append)',
       'from pyrsistent import pmap','from pyrsistent import *',
       'from pyrsistent import pvector as print','from pyrsistent import pvector as __builtins__',
       'P=1','__annotations__=P()','P(open("MUST_NOT_EXIST","w"))',
       'P(['+','.join(['1']*4097)+'])']
  for text in bad:
   path.write_text(PREFIX+text+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,c,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(text[:100],tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,c,path],d)
  for imp in ('import pyrsistent\n','import pyrsistent as M\n','from pyrsistent import pvector as P\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,c,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_pyrsistent' not in got.stdout;unused+=1
 print(f'PASS pyrsistent: {runs} reference binary runs, {stdout} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports')
if __name__=='__main__':main()
