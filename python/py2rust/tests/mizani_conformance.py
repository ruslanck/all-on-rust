"""Pinned native mizani bounds.rescale conformance for bounded literal inputs only."""
import argparse,hashlib,importlib.metadata,json,os,pathlib as P,random,stat,struct,subprocess as sp,sys,tempfile,zipfile
PINS={
 'mizani-0.14.6-py3-none-any.whl':('a3d3ec364018efaa0e259d530303576156bac7741faa66167c9b50aaf19c3d73',51),
 'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl':('704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507',924),
 'pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl':('fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045',1558),
 'python_dateutil-2.9.0.post0-py2.py3-none-any.whl':('a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427',25),
 'six-1.17.0-py2.py3-none-any.whl':('4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274',6),
}
HEAD='from mizani.bounds import rescale\nimport mizani.bounds as B\nimport mizani.bounds\nfrom mizani import bounds as C\nimport numpy as np\n'
CASES=[('print(len(rescale([0.0])))', 1), ('print(len(rescale([0.0],to=(0,1))))', 1), ('print(len(rescale([0.0],_from=(0,1))))', 1), ('print(len(rescale([0.0],to=(0,1),_from=None)))', 1), ('print(len(rescale([0.0],to=(0,1),_from=(0,1),other=1)))', 1), ('print(len(rescale([0.0],(0,1),(0,1))))', 1), ('print(len(rescale([0.0],to=(0,1),to=(0,1))))', 1), ('print(len(rescale([0.0],to=[0,1],_from=(0,1))))', 1), ('print(len(rescale([0.0],to=(0,),_from=(0,1))))', 1), ('print(len(rescale([0.0],to=(0,1),_from=(1,0))))', 1), ('print(len(rescale([0.0],to=(0,True),_from=(0,1))))', 1), ('print(len(rescale([0.0],to=(0,1.5),_from=(0,1))))', 1), ('print(len(rescale([0.0],to=(0,1000001),_from=(0,1))))', 1), ('print(len(rescale((0.0,),to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([[0.0]],to=(0,1),_from=(0,1))))', 1), ('x=[1]\nprint(len(rescale(x,to=(0,1),_from=(0,1))))', 2), ('print(len(rescale([True],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([0.5],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([1000001],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([1e999],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([float("nan")],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([-(-1)],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([1+0],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([open("MUST_NOT_EXIST","w")],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale([0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0],to=(0,1),_from=(0,1))))', 1), ('print(len(rescale(np.array([1.0]),to=(0,1),_from=(0,1))))', 1), ('print(len(rescale(np.array([1],dtype=np.int64),to=(0,1),_from=(0,1))))', 1), ('print(len(rescale(np.array([1.0],dtype=np.float64,copy=True),to=(0,1),_from=(0,1))))', 1), ('print(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0)))', 1), ('print(str(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))))', 1), ('print(bool(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))))', 1), ('print(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))==rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0)))', 1), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(x is x)', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(x+x)', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(x[0])', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(float(x[True]))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(float(x[0.0]))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\ni=0\nprint(float(x[i]))', 3), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(float(x[0:1]))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(float(x[0,0]))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(float(x[9223372036854775808]))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(float(x[-9223372036854775809]))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nx[0]=1', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nx.append(1)', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(x.tolist())', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(x.dtype)', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nfor v in x:\n    print(v)', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(list(x))', 2), ('x=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))\nprint(len(x[0]))', 2), ('__annotations__=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))', 1), ('__builtins__=rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))', 1), ('import mizani', 1), ('from mizani import rescale', 1), ('from mizani.bounds import censor', 1), ('from mizani.bounds import *', 1), ('from mizani.bounds import rescale as len', 1), ('import mizani.bounds as float', 1), ('rescale=1', 1), ('def f()->float:\n    return float(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))[0])\nprint(f())', 2)]
RUNTIME=[('print(float(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))[-3]))', b'IndexError: index -3 is out of bounds for axis 0 with size 2'), ('print(float(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))[2]))', b'IndexError: index 2 is out of bounds for axis 0 with size 2'), ('print(float(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))[-9223372036854775808]))', b'IndexError: index -9223372036854775808 is out of bounds for axis 0 with size 2'), ('print(float(rescale([0.0,1.0],to=(0.0,1.0),_from=(0.0,1.0))[9223372036854775807]))', b'IndexError: index 9223372036854775807 is out of bounds for axis 0 with size 2'), ('print(float(rescale([],to=(0,1),_from=(0,1))[-1]))', b'IndexError: index -1 is out of bounds for axis 0 with size 0'), ('print(float(rescale([],to=(0,1),_from=(0,1))[0]))', b'IndexError: index 0 is out of bounds for axis 0 with size 0')]

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--reference',required=True,type=P.Path)
 p.add_argument('--converter',default=P.Path(__file__).resolve().parents[1]/'py2rust.py',type=P.Path)
 p.add_argument('--rustc',default='rustc');a=p.parse_args();refdir=a.reference.resolve();conv=a.converter.resolve()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 e={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')};e.update(PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',PYTHONUTF8='1')
 native={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 stats=dict(cases=0,binaries=0,projections=0,bytes=0,atomic=0,runtime=0,unused=0);digest=hashlib.sha256()
 def run(argv,d,env=e):return sp.run(list(map(str,argv)),cwd=d,env=env,capture_output=True,timeout=140,stdin=sp.DEVNULL)
 with tempfile.TemporaryDirectory() as td:
  d=P.Path(td);ref=d/'reference';ref.mkdir()
  for file,(sha,count) in PINS.items():
   wheel=refdir/file;assert hashlib.sha256(wheel.read_bytes()).hexdigest()==sha,file
   with zipfile.ZipFile(wheel) as z:
    assert z.testzip() is None and sum(not i.is_dir() for i in z.infolist())==count,file
    for i in z.infolist():
     q=P.PurePosixPath(i.filename);assert not q.is_absolute() and '..' not in q.parts and '\\' not in i.filename and not stat.S_ISLNK(i.external_attr>>16)
     t=ref/i.filename;assert t.resolve().is_relative_to(ref)
     if i.is_dir():t.mkdir(parents=True,exist_ok=True)
     else:
      assert not t.exists();t.parent.mkdir(parents=True,exist_ok=True);data=z.read(i);t.write_bytes(data);assert t.read_bytes()==data
  refenv=e|{'PYTHONPATH':str(ref)}
  v=run([sys.executable,'-S','-c','import mizani,numpy,pandas,importlib.metadata as m;assert m.version("mizani")=="0.14.6" and numpy.__version__=="2.5.5" and pandas.__version__=="3.1.2";print(mizani.__file__,numpy.__file__,pandas.__file__,sep="\\n")'],d,refenv)
  assert (v.returncode,v.stdout.splitlines(),v.stderr)==(0,[str(ref/q/'__init__.py').encode() for q in ('mizani','numpy','pandas')],b''),v
  src=d/'t.py';rs=d/'t.rs';binary=d/'t'
  def translate(body):
   src.write_text(HEAD+body);r=run([sys.executable,conv,src,'-o',rs],d);assert r.returncode==0,(body[:1000],r.stderr)
   generated=rs.read_bytes();assert b'mod py_mizani' in generated and b'mod py_numpy' not in generated
  def both(body,kinds,error=None):
   translate(body);expected=run([sys.executable,'-S',src],d,refenv)
   if error is None:assert expected.returncode==0 and not expected.stderr,(expected,body[:1000])
   else:assert expected.returncode!=0 and expected.stderr.rstrip().endswith(error),expected
   for flags in ([],['-O']):
    r=run([a.rustc,'--edition=2021',*flags,rs,'-o',binary],d);assert r.returncode==0,r.stderr
    got=run([binary],d,native)
    if error is not None:
     assert got.returncode!=0 and error in got.stderr and got.stdout==expected.stdout and b't.py:6:' in got.stderr,got
     stats['runtime']+=1;continue
    assert got.returncode==0 and not got.stderr,got
    py=expected.stdout.splitlines();ru=got.stdout.splitlines();assert len(py)==len(ru)==len(kinds),(len(py),len(ru),len(kinds))
    for t,pv,rv in zip(kinds,py,ru):
     if t=='i':assert pv==rv,(pv,rv)
     else:
      x=struct.pack('>d',float(pv));y=struct.pack('>d',float(rv));assert x==y,(pv,rv,x.hex(),y.hex())
      digest.update(y);stats['projections']+=1
    stats['binaries']+=1;stats['bytes']+=len(got.stdout)
  rng=random.Random(2620146)
  fixtures=[([],0,1,0,1),([0.0],0,1,-0.0,1),([1.0],0,1,1,-0.0),([-1,0,1],-0.0,0.0,-0.0,0.0),([-1,0,1],0,0,7,-9),([-1,0,1,5,9,10,11],0,10,3,-1),([-1,0,1,5,9,10,11],0,10,0.0,-0.0),([-1,0,1,5,9,10,11],0,10,-0.0,0.0),([-1000000,-999999,0,999999,1000000],-1000000,1000000,1000000,-1000000),([0,1,2],0,2,7,7)]
  for n in (1,2,3,7,16,63,64,127,128,255,256):
   vals=[rng.choice([-1000000,1000000,-3,4,-0.0,0.0,rng.randint(-6,6)]) for _ in range(n)];fixtures.append((vals,-3,4,-7,11))
  for _ in range(56):
   a0,b0=sorted([rng.randint(-1000000,1000000),rng.randint(-1000000,1000000)])
   if rng.random()<0.15:b0=a0
   c0,d0=rng.randint(-1000000,1000000),rng.randint(-1000000,1000000)
   if rng.random()<0.15:d0=c0
   vals=[rng.choice([a0,b0,rng.randint(-1000000,1000000),rng.randint(a0,b0),-0.0,0.0]) for _ in range(rng.randrange(1,17))]
   fixtures.append((vals,a0,b0,c0,d0))
  # Alternate aliases/array-like entry points and keyword order. Limit each
  # compiled group to a small scalar projection batch to bound optimizer cost.
  bodies=['rescale','B.rescale','mizani.bounds.rescale','C.rescale'];lines=[];kinds=[]
  for pos,(vals,aa,bb,cc,dd) in enumerate(fixtures):
   n=len(vals);arg=repr(vals) if pos%2==0 else f'np.array({vals!r},dtype=np.float64)'
   kwargs=f'to=({cc!r},{dd!r}),_from=({aa!r},{bb!r})' if pos%2==0 else f'_from=({aa!r},{bb!r}),to=({cc!r},{dd!r})'
   expr=f'{bodies[pos%4]}({arg},{kwargs})'
   # Every projected index for short arrays; sampled boundaries for long arrays.
   idx=list(range(n)) if n<=16 else sorted(set([0,1,n//2,n-2,n-1]))
   group=[f'v{pos}={expr}',f'a{pos}=v{pos}',f'print(len(a{pos}))'];ks=['i']
   for i in idx:
    group += [f'print(float(a{pos}[{i}]))',f'print(float(v{pos}[{i-n}]))'];ks+=['f','f']
   if n:
    group += [f'v{pos}=rescale([1],to=(99,100),_from=(0,1))',f'print(float(a{pos}[-1]))'];ks+=['f']
   if len(kinds)+len(ks)>120 and lines:both('\n'.join(lines)+'\n',kinds);lines=[];kinds=[]
   lines+=group;kinds+=ks;stats['cases']+=1
  if lines:both('\n'.join(lines)+'\n',kinds)
  for statement,token in RUNTIME:both(statement+'\n',[],token)
  for statement,line in CASES:
   src.write_text(HEAD+statement+'\n')
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert r.returncode!=0 and not r.stdout and r.stderr,(statement,r)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),statement
    assert f't.py:{line+5}:'.encode() in r.stderr,(statement,line+5,r.stderr)
    assert not (d/'MUST_NOT_EXIST').exists();stats['atomic']+=1
  src.write_text('print(1)\n');a0=run([sys.executable,conv,src],d)
  src.write_text(HEAD+'print(1)\n');b0=run([sys.executable,conv,src],d)
  assert a0.returncode==b0.returncode==0 and a0.stdout==b0.stdout and b'mod py_mizani' not in b0.stdout;stats['unused']+=1
 print(json.dumps(stats), 'pinned CPython and native debug/optimized exact binary64 SHA256',digest.hexdigest())
if __name__=='__main__':main()
