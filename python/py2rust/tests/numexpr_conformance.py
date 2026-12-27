"""Pinned NumExpr f64 pairwise addition: exact binary64 numerical projections."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='d6a5d8fc7016bf6f6e1808b011510aa7c3bd75ec1407f7650874ec591db59f5e'
NP_PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numexpr as N\nfrom numexpr import evaluate as E\nfrom numexpr import evaluate\nimport numpy as P\nfrom numpy import array as A\n'
FUNS=['N.evaluate', 'E', 'evaluate']
REJECTS=["print(len(E('a+b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a - b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b')))\n", "print(len(E('a + b',local_dict={})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'x':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64),'c':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),**{}})))\n", "print(len(E('a + b',local_dict={'a':P.array([1],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([True],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1e309],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([--1.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0+2.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([[1.0]],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array((1.0,),dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float32),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype='float64'),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64,copy=True),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([1.0,2.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([],dtype=P.float64)})))\n", "print(len(N.evaluate('a + b',local_dict={'b':P.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],dtype=P.float64),'a':P.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([open('MUST_NOT_EXIST','w').write('x')],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)},global_dict={})))\n", "print(len(E('a + b',local_dict={'a':P.array([1.0],dtype=P.float64),'b':P.array([1.0],dtype=P.float64)},optimization='none')))\n", "data=[1]\nprint(len(E('a + b',local_dict={'a':P.array(data,dtype=P.float64),'b':P.array([1.0],dtype=P.float64)})))\n", "q=N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})\nprint(q)\n", "print(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)}))\n", "print(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})[0])\n", "print(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)}).shape)\n", "print(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)}).shape[1])\n", "print(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)}).shape[False])\n", "print(float(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})[False]))\n", "print(float(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})[:]))\n", "i=0\nprint(float(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})[i]))\n", "print(float(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})[2**128]))\n", "print(int(N.evaluate('a + b',local_dict={'b':P.array([2.0],dtype=P.float64),'a':P.array([1.0],dtype=P.float64)})[0]))\n", 'print(N.re_evaluate())\n', 'from numexpr import evaluate as print\nprint(1)\n', 'from numexpr import *\nprint(1)\n', 'from numexpr import re_evaluate\nprint(1)\n', 'from numpy import float64\nprint(1)\n', "E=1\nprint(len(E('a + b',local_dict={'a':A([1.0],dtype=P.float64),'b':A([2.0],dtype=P.float64)})))\n", "P=1\nprint(len(E('a + b',local_dict={'a':A([1.0],dtype=P.float64),'b':A([2.0],dtype=P.float64)})))\n", "def f(E: int) -> int:\n return len(E('a + b',local_dict={'a':A([1.0],dtype=P.float64),'b':A([2.0],dtype=P.float64)}))\nprint(f(0))\n", "x: int=1\n__annotations__=1\nprint(len(E('a + b',local_dict={'a':A([1.0],dtype=P.float64),'b':A([2.0],dtype=P.float64)})))\n"]
def expr(a,b,i=0):
 f=FUNS[i%3];ctor=('P.array','A')[i%2]
 x=f"{ctor}({a!r},dtype=P.float64)";y=f"{ctor}({b!r},dtype=P.float64)"
 mapping="{'a':"+x+",'b':"+y+"}" if i%2 else "{'b':"+y+",'a':"+x+"}"
 return f"{f}('a + b',local_dict={mapping})"
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--numpy-reference",type=Path,required=True);p.add_argument("--numpy-reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();npref=a.numpy_reference_dir.resolve()
 verify(a.reference.resolve(),ref,PIN);verify(a.numpy_reference.resolve(),npref,NP_PIN)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",NUMEXPR_MAX_THREADS="1",NUMEXPR_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,npref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","NUMEXPR_MAX_THREADS":"1","NUMEXPR_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}
 M=sys.float_info.max;m=5e-324
 docs=[([],[]),([0.0,-0.0,0.0,-0.0],[-0.0,-0.0,0.0,0.0]),([M,-M,M,-M],[M,-M,-M,M]),([m,-m,m,-m],[m,-m,-m,m]),([1.0]*256,[2.0]*256),([sys.float_info.min,-sys.float_info.min],[m,-m])]
 r=random.Random(233)
 def random_finite():
  while True:
   x=struct.unpack(">d",struct.pack(">Q",r.getrandbits(64)))[0]
   if math.isfinite(x):return x
 edge=[0.0,-0.0,m,-m,M,-M,sys.float_info.min,-sys.float_info.min,1.0,-1.0]
 for i in range(160):
  n=r.randrange(1,17);xs=[];ys=[]
  for j in range(n):
   x=r.choice((random_finite(),r.choice(edge),r.uniform(-1e100,1e100)))
   y=r.choice((random_finite(),r.choice(edge),-x,x))
   xs.append(x);ys.append(y)
  docs.append((xs,ys))
 numeric=shapes=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 def bits(x):return struct.pack(">d",x)
 with tempfile.TemporaryDirectory(prefix="aor-numexpr-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import numexpr,numpy,sys,platform,importlib.metadata as m;assert sys.argv[1] in numexpr.__file__ and sys.argv[2] in numpy.__file__ and m.version('numexpr')=='2.14.2' and m.version('numpy')=='2.5.5';assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,npref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER;kind=[]
   for j,(xs,ys) in enumerate(batch):
    e=expr(xs,ys,i+j);code+=f"print(len({e}),{e}.shape[0],{e}.shape[-1])\n";kind.append('shape')
    for k in (range(len(xs)) if len(xs)<32 else (0,1,len(xs)//2,len(xs)-1,-1)):
     code+=f"print(float({e}[{k}]))\n";kind.append('float')
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout.splitlines();ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_numexpr" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.splitlines();assert not out.stderr and len(got)==len(expected)==len(kind)
    for k,x,y in zip(kind,expected,got):
     if k=='shape':assert x==y,(x,y);shapes+=1;digest.update(y+b"\n")
     else:
      a0,b0=float(x),float(y);assert not math.isnan(a0) and not math.isnan(b0) and bits(a0)==bits(b0),(x,y)
      numeric+=1;digest.update(bits(b0))
    bins+=1
  for xs,ys,k in (([],[],0),([0.0],[0.0],1),([0.0],[0.0],-2),([0.0],[0.0],(1<<127)-1),([0.0],[0.0],-(1<<127))):
   src.write_text(HEADER+f'print(float({expr(xs,ys)}[{k}]))\n');q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and b"IndexError" in q.stderr
   detail=q.stderr.split(b"IndexError: ")[-1].strip();ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021",rust,"-o",exe]));got=run([exe],{"PATH":""});assert got.returncode!=0 and not got.stdout and b"IndexError: "+detail in got.stderr;failures+=1
  for s in REJECTS:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import numexpr\n","import numexpr as N\n","from numexpr import evaluate\n","from numexpr import evaluate as E\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_numexpr" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{numeric} exact binary64 projections/{shapes} exact shape projections SHA{digest.hexdigest()}, {failures} runtime IndexError references, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
