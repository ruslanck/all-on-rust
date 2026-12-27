"""Pinned SciPy f64 expit actual native parity, numerical tolerance rather than text parity."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218'
NP_PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import scipy as S\nimport scipy.special as SP\nfrom scipy import special as T\nfrom scipy.special import expit as E\nimport numpy as N\nfrom numpy import array as A\n'
FUNS=['S.special.expit', 'SP.expit', 'T.expit', 'E']
REJECTS=['print(len(E(N.array([1],dtype=N.float64))))\n', 'print(len(E(N.array([True],dtype=N.float64))))\n', 'print(len(E(N.array([1.0+2.0],dtype=N.float64))))\n', 'print(len(E(N.array([--1.0],dtype=N.float64))))\n', 'print(len(E(N.array([1e309],dtype=N.float64))))\n', "print(len(E(N.array([float('nan')],dtype=N.float64))))\n", 'print(len(E(N.array([[1.0]],dtype=N.float64))))\n', 'print(len(E(N.array((1.0,),dtype=N.float64))))\n', 'print(len(E(N.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],dtype=N.float64))))\n', 'print(len(E(N.array([1.0]))))\n', 'print(len(E(N.array([1.0],N.float64))))\n', "print(len(E(N.array([1.0],dtype='float64'))))\n", 'print(len(E(N.array([1.0],dtype=N.float32))))\n', 'print(len(E(N.array([1.0],dtype=N.int64))))\n', 'print(len(E(N.array([1.0],dtype=N.float64,copy=True))))\n', 'print(len(E(N.array([1.0],dtype=N.float64),out=None)))\n', 'print(len(E(N.array([1.0],dtype=N.float64),None)))\n', 'print(len(E([1.0])))\n', "print(len(E(N.array([open('MUST_NOT_EXIST','w').write('x')],dtype=N.float64))))\n", 'data=[1]\nprint(len(E(N.array(data,dtype=N.float64))))\n', 'a=N.array([1.0],dtype=N.float64)\nprint(len(E(a)))\n', 'q=E(N.array([1.0],dtype=N.float64))\nprint(q)\n', 'print(E(N.array([1.0],dtype=N.float64)))\n', 'print(E(N.array([1.0],dtype=N.float64))[0])\n', 'print(E(N.array([1.0],dtype=N.float64)).shape)\n', 'print(E(N.array([1.0],dtype=N.float64)).shape[1])\n', 'print(E(N.array([1.0],dtype=N.float64)).shape[False])\n', 'print(float(E(N.array([1.0],dtype=N.float64))[False]))\n', 'print(float(E(N.array([1.0],dtype=N.float64))[:]))\n', 'i=0\nprint(float(E(N.array([1.0],dtype=N.float64))[i]))\n', 'print(float(E(N.array([1.0],dtype=N.float64))[2**128]))\n', 'print(int(E(N.array([1.0],dtype=N.float64))[0]))\n', 'print(len(S.expit(N.array([1.0],dtype=N.float64))))\n', 'print(len(S.special.logit(N.array([1.0],dtype=N.float64))))\n', 'print(N.float64)\n', 'print(N.array([1.0],dtype=N.float64))\n', 'from scipy.special import expit as print\nprint(1)\n', 'from scipy.special import *\nprint(1)\n', 'from scipy import expit\nprint(1)\n', 'from scipy import optimize\nprint(1)\n', 'from numpy import float64\nprint(1)\n', 'S=1\nprint(len(S.special.expit(N.array([1.0],dtype=N.float64))))\n', 'E=1\nprint(len(E(N.array([1.0],dtype=N.float64))))\n', 'N=1\nprint(len(E(A([1.0],dtype=N.float64))))\n', 'def f(E: int) -> int:\n return len(E(N.array([1.0],dtype=N.float64)))\nprint(f(0))\n', 'x: int=1\n__annotations__=1\nprint(len(E(N.array([1.0],dtype=N.float64))))\n']
def expr(v,i=0):
 f=FUNS[i%4];a=('N.array','A')[i%2]
 return f'{f}({a}({v!r},dtype=N.float64))'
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
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,npref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 edge=-709.782712893384
 near=[edge]
 x=edge
 for j in range(8):x=math.nextafter(x,math.inf);near.append(x)
 x=edge
 for j in range(8):x=math.nextafter(x,-math.inf);near.append(x)
 docs=[[],[-1000.0,-710.0,-709.0,-708.0,-700.0,-1.0,0.0,-0.0,1.0,700.0,710.0,1000.0],[-sys.float_info.max,sys.float_info.max,-5e-324,5e-324],near,[0.0]*256]
 r=random.Random(228)
 for i in range(180):
  n=r.randrange(1,17)
  docs.append([r.choice((r.uniform(-1000,1000),r.uniform(-1,1),r.uniform(-710,-700),r.uniform(30,40),r.uniform(-30,-20))) for _ in range(n)])
 numeric=shapes=bins=atomics=inert=failures=maxulp=0;digest=hashlib.sha256()
 def bits(x):return struct.unpack(">Q",struct.pack(">d",x))[0]
 with tempfile.TemporaryDirectory(prefix="aor-scipy-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import scipy,numpy,sys,platform,importlib.metadata as m;assert sys.argv[1] in scipy.__file__ and sys.argv[2] in numpy.__file__ and m.version('scipy')=='1.18.1' and m.version('numpy')=='2.5.5';assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,npref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER;kind=[]
   for j,v in enumerate(batch):
    e=expr(v,i+j);code+=f"print(len({e}),{e}.shape[0],{e}.shape[-1])\n";kind.append('shape')
    for k in (range(len(v)) if len(v)<32 else (0,1,len(v)//2,len(v)-1,-1)):
     code+=f"print(float({e}[{k}]))\n";kind.append('float')
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout.splitlines();ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_scipy" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.splitlines();assert not out.stderr and len(got)==len(expected)==len(kind)
    for k,x,y in zip(kind,expected,got):
     if k=='shape':assert x==y,(x,y);shapes+=1;digest.update(y+b"\n")
     else:
      a0,b0=float(x),float(y);assert math.isfinite(a0) and math.isfinite(b0) and 0<=a0<=1 and 0<=b0<=1
      if a0==0.0 or b0==0.0:assert bits(a0)==bits(b0),(x,y);ulp=0
      else:ulp=abs(bits(a0)-bits(b0));assert ulp<=4,(x,y,ulp)
      maxulp=max(maxulp,ulp);numeric+=1;digest.update(struct.pack(">d",b0))
    bins+=1
  for v,k in (([],0),([0.0],1),([0.0],-2),([0.0],(1<<127)-1),([0.0],-(1<<127))):
   src.write_text(HEADER+f'print(float({expr(v)}[{k}]))\n');q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and b"IndexError" in q.stderr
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
  for decl in ("import scipy\n","import scipy as S\n","import scipy.special\n","import scipy.special as SP\n","from scipy import special\n","from scipy.special import expit as E\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_scipy" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{numeric} float comparisons max {maxulp} ULP/{shapes} exact shape projections SHA{digest.hexdigest()}, {failures} runtime IndexError references, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
