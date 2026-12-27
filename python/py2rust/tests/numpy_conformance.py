"""Pinned NumPy int64 ndarray shape and modular sum with actual Rust parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nfrom numpy import array as A\nfrom numpy import int64 as I\nfrom numpy import sum as NS\n'
REJECTS=['print(N.array([True],dtype=I))\n', 'print(N.array([False],dtype=I))\n', 'print(N.array([1.0],dtype=I))\n', 'print(N.array([[1]],dtype=I))\n', 'print(N.array((1,),dtype=I))\n', 'print(N.array([1+2],dtype=I))\n', 'print(N.array([--1],dtype=I))\n', 'print(N.array([-(1<<63)],dtype=I))\n', 'print(N.array([-9223372036854775809],dtype=I))\n', 'print(N.array([9223372036854775808],dtype=I))\n', 'print(N.array([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],dtype=I))\n', 'print(N.array([1]))\n', 'print(N.array([1],I))\n', "print(N.array([1],dtype='int64'))\n", 'print(N.array([1],dtype=N.int32))\n', 'print(N.array([1],dtype=I,copy=True))\n', 'print(N.array(object=[1],dtype=I))\n', 'print(N.array([*[]],dtype=I))\n', 'values=[1]\nprint(N.array(values,dtype=I).shape)\n', "print(N.array([open('MUST_NOT_EXIST','w').write('x')],dtype=I))\n", 'print(N.array([1],dtype=I))\n', 'print(bool(N.array([1],dtype=I)))\n', 'print(N.array([1],dtype=I)[0])\n', 'print(N.array([1],dtype=I).ndim)\n', 'print(N.array([1],dtype=I).dtype)\n', 'print(N.array([1],dtype=I).sum())\n', 'print(N.array([1],dtype=I).sum(dtype=N.int32))\n', 'print(N.array([1],dtype=I).sum(dtype=I,axis=0))\n', 'print(N.array([1],dtype=I).sum(I))\n', 'print(N.sum(N.array([1],dtype=I)))\n', 'print(N.sum([1],dtype=I))\n', 'print(NS(N.array([1],dtype=I),dtype=I,keepdims=True))\n', 'print(N.array([1],dtype=I).reshape(1,1))\n', 'print(N.array([1],dtype=I).shape[:])\n', 'print(N.array([1],dtype=I).shape[False])\n', 'print(N.array([1],dtype=I).sum(dtype=I)+1)\n', 'print(N.array([1],dtype=I).sum(dtype=I)==1)\n', 'print(N.array([1],dtype=I)==N.array([1],dtype=I))\n', 'print(N.array([1],dtype=I).shape==N.array([1],dtype=I).shape)\n', 'print(I(1))\n', 'print(I)\n', 'print(N.int64)\n', 'a=A([1],dtype=I)\na[0]=2\n', 'a=A([1],dtype=I)\na.shape=(1,1)\n', 'a=A([1],dtype=I)\na.resize(2)\n', 'from numpy import array as print\nprint(1)\n', 'from numpy import *\nprint(1)\n', 'from numpy import zeros\nprint(1)\n', 'from numpy import sum\nprint(1)\n', 'A=1\nprint(A([1],dtype=I).shape)\n', 'I=1\nprint(A([1],dtype=I).shape)\n', 'N=1\nprint(N.array([1],dtype=I).shape)\n', 'def f(I: int) -> int:\n return int(A([1],dtype=I).sum(dtype=I))\nprint(f(0))\n', 'x: int=1\n__annotations__=1\nprint(A([1],dtype=I).shape)\n', '__annotations__=A([1],dtype=I)\nprint(1)\n']
L=-(1<<63);U=(1<<63)-1
def expr(values,i=0):
 f=('N.array','A')[i%2];dtype=('N.int64','I')[i%2]
 return f'{f}({values!r},dtype={dtype})'
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args();wheel=a.reference.resolve();ref=a.reference_dir.resolve()
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 # Verify the already extracted reference against each pinned wheel member, no install.
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 docs=[[],[0],[L],[U],[L,-1],[U,1],[L,L],[U,U],[L,U,L,U],[U]*256,[L]*256,[U,L]*128,list(range(256))]
 r=random.Random(227)
 for i in range(160):
  n=r.randrange(0,257)
  docs.append([r.choice((L,U,-1,0,1,r.randrange(L,U+1))) for _ in range(n)])
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-numpy-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import numpy,sys,platform,importlib.metadata as m;assert sys.argv[1] in numpy.__file__ and m.version('numpy')=='2.5.5';assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER
   for j,v in enumerate(batch):
    code+=f"a={expr(v,i+j)}\nshape=a.shape\ns=a.sum(dtype=I)\nprint(shape,len(a),len(shape),shape[0],shape[-1],bool(shape))\nprint(s,int(s),str(s),bool(s))\nprint(NS(a,dtype=N.int64))\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_numpy" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  for index in ("1","-2","170141183460469231731687303715884105727"):
   src.write_text(HEADER+f'print({expr([0],0)}.shape[{index}])\n');q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and b"IndexError" in q.stderr
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021",rust,"-o",exe]));got=run([exe],{"PATH":""});assert got.returncode!=0 and not got.stdout and b"IndexError" in got.stderr;failures+=1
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
  for decl in ("import numpy\n","import numpy as N\n","from numpy import array\n","from numpy import int64 as I\n","from numpy import sum as NS\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_numpy" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} runtime IndexError references, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
