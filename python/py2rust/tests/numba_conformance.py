"""Pinned Numba njit: fixed synthetic reference only, static native f64 addition parity."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='8b33fee239194b9b6cb9b176f3c2563b94e5882fd846748ad0cf960daeee5406'
LLVM_PIN='d501e5103076b9a14be885d2574dc2f6793171aa54a853d1244e011d476f1399'
NP_PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numba as N\nfrom numba import njit as J\nfrom numba import njit\n'
DEFS='@N.njit\ndef f(a: float,b: float)->float:\n return a+b\n@J\ndef g(x:float,y:float)->float:\n return x+y\n@njit\ndef h(first:float,second:float)->float:\n return first+second\ndef plain(x:float,y:float)->float:\n return x-y\n'
FUNS=['f', 'g', 'h']
REJECTS=['@J()\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1.0,2.0))\n', '@J(cache=True)\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1.0,2.0))\n', '@J\n@N.njit\ndef f(a:float,b:float)->float:\n return a+b\n', '@J\nasync def f(a:float,b:float)->float:\n return a+b\n', '@J\ndef f(a,b)->float:\n return a+b\n', '@J\ndef f(a:int,b:float)->float:\n return a+b\n', '@J\ndef f(a:float,b:float):\n return a+b\n', '@J\ndef f(a:float,b:float)->int:\n return a+b\n', '@J\ndef f(a:float)->float:\n return a+a\n', '@J\ndef f(a:float,b:float=1.0)->float:\n return a+b\n', '@J\ndef f(a:float,/,b:float)->float:\n return a+b\n', '@J\ndef f(a:float,*,b:float)->float:\n return a+b\n', '@J\ndef f(a:float,*b:float)->float:\n return a+b\n', '@J\ndef f(a:float,b:float,**kw:float)->float:\n return a+b\n', "@J\ndef f(a:float,b:float)->float:\n 'doc'\n return a+b\n", '@J\ndef f(a:float,b:float)->float:\n c=a+b\n return c\n', '@J\ndef f(a:float,b:float)->float:\n return b+a\n', '@J\ndef f(a:float,b:float)->float:\n return a-b\n', '@J\ndef f(a:float,b:float)->float:\n return a+a\n', '@J\ndef f(a:float,b:float)->float:\n return a+b+1.0\n', "@J\ndef f(a:float,b:float)->float:\n return open('MUST_NOT_EXIST','w').write('x')\n", '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(True,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1e309,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1.0+2.0,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(--1.0,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(float(1),2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(1.0,2.0,3.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f(a=1.0,b=2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nv=1.0\nprint(f(v,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\ng=f\nprint(g(1.0,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f.signatures)\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(f.py_func(1.0,2.0))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nf=1\nprint(f)\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\ndef g()->float:\n return f(1.0,2.0)\nprint(g())\n', 'print(J())\n', 'print(J)\n', 'import inspect\n@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(str(inspect.signature(f)))\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\n__builtins__=1\nprint(f(1.0,2.0))\n', 'from numba import njit as print\nprint(1)\n', 'from numba import *\nprint(1)\n', 'from numba import jit\nprint(1)\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nprint(N.njit(f))\n', '@J\ndef f0(a:float,b:float)->float:\n return a+b\n@J\ndef f1(a:float,b:float)->float:\n return a+b\n@J\ndef f2(a:float,b:float)->float:\n return a+b\n@J\ndef f3(a:float,b:float)->float:\n return a+b\n@J\ndef f4(a:float,b:float)->float:\n return a+b\n@J\ndef f5(a:float,b:float)->float:\n return a+b\n@J\ndef f6(a:float,b:float)->float:\n return a+b\n@J\ndef f7(a:float,b:float)->float:\n return a+b\n@J\ndef f8(a:float,b:float)->float:\n return a+b\n@J\ndef f9(a:float,b:float)->float:\n return a+b\n@J\ndef f10(a:float,b:float)->float:\n return a+b\n@J\ndef f11(a:float,b:float)->float:\n return a+b\n@J\ndef f12(a:float,b:float)->float:\n return a+b\n@J\ndef f13(a:float,b:float)->float:\n return a+b\n@J\ndef f14(a:float,b:float)->float:\n return a+b\n@J\ndef f15(a:float,b:float)->float:\n return a+b\n@J\ndef f16(a:float,b:float)->float:\n return a+b\nprint(1)\n', '@J\ndef f(a:float,b:float)->float:\n return a+b\nx: int=1\n__annotations__=1\nprint(f(1.0,2.0))\n']
def expr(a,b,i=0):return f'{FUNS[i%3]}({a!r},{b!r})'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--llvmlite-reference",type=Path,required=True);p.add_argument("--llvmlite-reference-dir",type=Path,required=True);p.add_argument("--numpy-reference",type=Path,required=True);p.add_argument("--numpy-reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();llvm=a.llvmlite_reference_dir.resolve();npref=a.numpy_reference_dir.resolve()
 for w,d,pin in ((a.reference,ref,PIN),(a.llvmlite_reference,llvm,LLVM_PIN),(a.numpy_reference,npref,NP_PIN)):verify(w.resolve(),d,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","NUMBA","LLVMLITE"))};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",NUMBA_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,llvm,npref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","NUMBA_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1"}
 M=sys.float_info.max;m=5e-324
 docs=[(0.0,0.0),(-0.0,-0.0),(0.0,-0.0),(-0.0,0.0),(M,M),(-M,-M),(M,-M),(-M,M),(m,m),(-m,-m),(m,-m),(sys.float_info.min,-m)]
 r=random.Random(235)
 def random_finite():
  while True:
   x=struct.unpack(">d",struct.pack(">Q",r.getrandbits(64)))[0]
   if math.isfinite(x):return x
 edge=[0.0,-0.0,m,-m,M,-M,sys.float_info.min,-sys.float_info.min,1.0,-1.0]
 for i in range(320):
  x=r.choice((random_finite(),r.choice(edge),r.uniform(-1e100,1e100)))
  y=r.choice((random_finite(),r.choice(edge),-x,x))
  docs.append((x,y))
 numeric=bins=atomics=inert=0;digest=hashlib.sha256()
 def bits(x):return struct.pack(">d",x)
 with tempfile.TemporaryDirectory(prefix="aor-numba-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import numba,llvmlite,numpy,sys,platform,importlib.metadata as m;assert all(root in mod.__file__ for root,mod in zip(sys.argv[1:],(numba,llvmlite,numpy)));assert [m.version(x) for x in ('numba','llvmlite','numpy')]==['0.68.1','0.50.0','2.5.5'];assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,llvm,npref],refenv))
  # Only this fixed fixture's known typed @njit additions are JIT-compiled by the pinned reference.
  # All unsupported Python snippets below are fed only to the non-executing converter.
  for i in range(0,len(docs),64):
   batch=docs[i:i+64];code=HEADER+DEFS+''.join(f'print({expr(x,y,i+j)})\n' for j,(x,y) in enumerate(batch))
   src.write_text(code,encoding="utf-8")
   refq=ok(run([sys.executable,"-S",src],refenv));assert not refq.stderr
   expected=refq.stdout.splitlines();ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_numba" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.splitlines();assert not out.stderr and len(got)==len(expected)
    for x,y in zip(expected,got):
     a0,b0=float(x),float(y);assert not math.isnan(a0) and not math.isnan(b0) and bits(a0)==bits(b0),(x,y);numeric+=1;digest.update(bits(b0))
    bins+=1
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
  for decl in ("import numba\n","import numba as N\n","from numba import njit\n","from numba import njit as J\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_numba" not in got;inert+=1
 print(f"PASS {len(docs)} pinned pairs/{bins} actual debug+opt binaries/{numeric} exact binary64 projections SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
