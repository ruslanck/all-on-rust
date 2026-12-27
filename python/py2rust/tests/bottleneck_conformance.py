"""Pinned Bottleneck sequential f64 nanmean, numerical and canonical-NaN proofs."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='80efa32021fe3d7978b7e37f8ae99fa26e95309736b4ad7c5c983598c3534c9a'
NP_PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import bottleneck as B\nfrom bottleneck import nanmean as M\nfrom bottleneck import nanmean\nimport numpy as P\nfrom numpy import array as A\n'
FUNS=['B.nanmean', 'M', 'nanmean']
REJECTS=['print(M(P.array([1],dtype=P.float64)))\n', 'print(M(P.array([True],dtype=P.float64)))\n', 'print(M(P.array([None],dtype=P.float64)))\n', 'print(M(P.array([1e309],dtype=P.float64)))\n', 'print(M(P.array([P.inf],dtype=P.float64)))\n', 'print(M(P.array([-P.nan],dtype=P.float64)))\n', "print(M(P.array([float('nan')],dtype=P.float64)))\n", 'print(M(P.array([1.0+2.0],dtype=P.float64)))\n', 'print(M(P.array([--1.0],dtype=P.float64)))\n', 'print(M(P.array([[1.0]],dtype=P.float64)))\n', 'print(M(P.array((1.0,),dtype=P.float64)))\n', 'print(B.nanmean(P.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],dtype=P.float64)))\n', 'print(M(P.array([1.0])))\n', 'print(M(P.array([1.0],P.float64)))\n', "print(M(P.array([1.0],dtype='float64')))\n", 'print(M(P.array([1.0],dtype=P.float32)))\n', 'print(M(P.array([1.0],dtype=P.float64,copy=True)))\n', 'print(M(P.array([1.0],dtype=P.float64),axis=0))\n', 'print(M(P.array([1.0],dtype=P.float64),0))\n', 'print(M([1.0]))\n', 'print(M(a=P.array([1.0],dtype=P.float64)))\n', 'data=[1]\nprint(M(P.array(data,dtype=P.float64)))\n', 'arr=P.array([1.0],dtype=P.float64)\nprint(M(arr))\n', "print(M(P.array([open('MUST_NOT_EXIST','w').write('x')],dtype=P.float64)))\n", 'print(B.nansum(P.array([1.0],dtype=P.float64)))\n', 'print(P.nan)\n', 'print(P.array([1.0],dtype=P.float64))\n', 'from bottleneck import nanmean as print\nprint(1)\n', 'from bottleneck import *\nprint(1)\n', 'from bottleneck import nansum\nprint(1)\n', 'from numpy import nan\nprint(1)\n', 'from numpy import float64\nprint(1)\n', 'M=1\nprint(M(P.array([1.0],dtype=P.float64)))\n', 'P=1\nprint(M(A([1.0],dtype=P.float64)))\n', 'def f(M: int) -> float:\n return M(P.array([1.0],dtype=P.float64))\nprint(f(0))\n', 'x: int=1\n__annotations__=1\nprint(M(P.array([1.0],dtype=P.float64)))\n']
def expr(v,i=0):
 f=FUNS[i%3];ctor=('P.array','A')[i%2]
 values='['+', '.join('P.nan' if x is None else repr(x) for x in v)+']'
 return f'{f}({ctor}({values},dtype=P.float64))'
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
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,npref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1"}
 M=sys.float_info.max;m=5e-324
 docs=[[],[None],[None]*256,[-0.0],[-m,0.0],[m,0.0],[M,M],[-M,-M],[M,-M],[1e16,1.0,-1e16,1.0],[1e16,1.0,-1e16,1.0]*64,[None,0.0,None,-0.0],[1.0]*256]
 r=random.Random(234)
 def random_finite():
  while True:
   x=struct.unpack(">d",struct.pack(">Q",r.getrandbits(64)))[0]
   if math.isfinite(x):return x
 edge=[None,0.0,-0.0,m,-m,M,-M,sys.float_info.min,-sys.float_info.min,1.0,-1.0,1e16,-1e16]
 for n in range(257):
  docs.append([r.choice((random_finite(),r.choice(edge),r.uniform(-1e100,1e100))) for _ in range(n)])
 numeric=nans=bins=atomics=inert=direct=0;digest=hashlib.sha256()
 def bits(x):return struct.pack(">d",x)
 with tempfile.TemporaryDirectory(prefix="aor-bottleneck-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import bottleneck,numpy,sys,platform,importlib.metadata as m;assert sys.argv[1] in bottleneck.__file__ and sys.argv[2] in numpy.__file__ and m.version('bottleneck')=='1.6.1' and m.version('numpy')=='2.5.5';assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,npref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER+''.join(f'print({expr(v,i+j)})\n' for j,v in enumerate(batch))
   src.write_text(code,encoding="utf-8")
   refq=ok(run([sys.executable,"-S",src],refenv));assert not refq.stderr
   expected=refq.stdout.splitlines();ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_bottleneck" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.splitlines();assert not out.stderr and len(got)==len(expected)
    for x,y in zip(expected,got):
     a0,b0=float(x),float(y)
     if math.isnan(a0):assert x==y==b"nan";nans+=1;digest.update(y+b"\n")
     else:assert not math.isnan(b0) and bits(a0)==bits(b0),(x,y);numeric+=1;digest.update(bits(b0))
    bins+=1
  # Text cannot reveal NaN payload/sign, so independently test exact native function bits.
  driver=d/"bits.rs"
  implementation=(converter.parent/"native"/"bottleneck.rs").read_text()
  driver.write_text('mod py_rt {#[derive(Clone,Copy)] pub struct Pos; pub fn fail(_:Pos,s:&str)->!{panic!("{}",s)}}\nmod py_bottleneck {\n'+implementation+'\n}\nfn main(){let m=f64::from_bits(1);let n=f64::from_bits(0x7ff8000000000000);let vals:[(&[f64],u64);6]=[(&[],0x7ff8000000000000),(&[n,n],0x7ff8000000000000),(&[-0.0],0),(&[-m,0.0],1u64<<63),(&[f64::MAX,f64::MAX],0x7ff0000000000000),(&[-f64::MAX,-f64::MAX],0xfff0000000000000)];for (v,b) in vals{assert_eq!(py_bottleneck::nanmean(v,py_rt::Pos).to_bits(),b)}}')
  for level in ("0","3"):
   ok(run([a.rustc,"--edition=2021","-C","opt-level="+level,driver,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stdout and not out.stderr;direct+=6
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
  for decl in ("import bottleneck\n","import bottleneck as B\n","from bottleneck import nanmean\n","from bottleneck import nanmean as M\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_bottleneck" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{numeric} exact binary64 projections/{nans} NaN text/{direct} direct exact native bits SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
