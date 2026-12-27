"""Pinned einops bounded signed64 rectangular transpose, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('einops-0.8.2-py3-none-any.whl', '54058201ac7087911181bfec4af6091bb59380360f069276601256a76af08193'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nimport einops as E\nimport einops\nfrom einops import rearrange as R\n'
REJECTS=["print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> h w').shape[0])\n", "print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w->w h').shape[0])\n", "print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),pattern='h w -> w h').shape[0])\n", "print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64 ,h=2),'h w -> w h').shape[0])\n", 'print(R().shape[0])\n', 'print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64)).shape[0])\n', "print(R(N.array([],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[1], [1, 2]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[1.0]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[True]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[9223372036854775808]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[-9223372036854775809]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[--1]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.float64),'h w -> w h').shape[0])\n", "print(R(N.array([[1, 2, 3], [4, 5, 6]]),'h w -> w h').shape[0])\n", "print(R(N.array([[open('MUST_NOT_EXIST','w').write('x')]],dtype=N.int64),'h w -> w h').shape[0])\n", "print(R([[1,2]],'h w -> w h').shape[0])\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x)\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(bool(x))\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x==x)\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x is x)\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x[0,0])\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x.shape)\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x.dtype)\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x.tolist())\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(int(x[0]))\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(int(x[0,0,0]))\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(int(x[17,0]))\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\ni=0\nprint(int(x[i,0]))\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(int(x[0,True]))\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x.shape[2])\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nx[0,0]=1\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x+1)\n", "arr=N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64)\nprint(R(arr,'h w -> w h').shape[0])\n", "p='h w -> w h'\nprint(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),p).shape[0])\n", 'import einops as int\nprint(1)\n', 'from einops import reduce\nprint(1)\n', 'from einops import *\nprint(1)\n', "__annotations__=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(1)\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(int(x))\n", "print(R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h',h=2).shape[0])\n", "x=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\nprint(x[0:1])\n"]
GOLDEN="import numpy as N\nimport einops as E\nimport einops\nfrom einops import rearrange as R\nx=R(N.array([[1, 2, 3], [4, 5, 6]],dtype=N.int64),'h w -> w h')\ny=x\nprint(len(x),y.shape[0],x.shape[-1])\nprint(int(x[0,0]),int(x[0,1]),int(y[-1,0]),int(y[-1,-1]))\nprint(int(E.rearrange(N.array([[-9223372036854775808, 9223372036854775807]],dtype=N.int64),'h w -> w h')[0,0]),int(einops.rearrange(N.array([[-9223372036854775808, 9223372036854775807]],dtype=N.int64),'h w -> w h')[-1,0]))\nprint(einops.rearrange(N.array([[1], [2], [3]],dtype=N.int64),'h w -> w h').shape[1])\n"
GOLDEN_EXPECTED=b'3 3 2\n1 4 3 6\n-9223372036854775808 9223372036854775807\n3\n'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def mat(m):return 'N.array('+repr(m)+',dtype=N.int64)'
def expr(v,ctor='R'):return f"{ctor}({mat(v)},'h w -> w h')"
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("einops","numpy")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(249);lo=-(1<<63);hi=(1<<63)-1
 docs=[[[lo]],[[lo,hi,0,-1]],[[lo],[hi],[0],[-1]],[[row*16+col for col in range(16)] for row in range(16)]]
 for i in range(32):
  h=r.randrange(1,17);w=r.randrange(1,17)
  docs.append([[r.choice((lo,hi,0,-1,r.randrange(lo,hi+1))) for _ in range(w)] for _ in range(h)])
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-einops-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import einops,numpy,sys,importlib.metadata as md;assert all(p in m.__file__ for p,m in zip(sys.argv[1:],(einops,numpy)));assert einops.__version__==md.version('einops')=='0.8.2' and numpy.__version__=='2.5.5' and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  cases=[(GOLDEN,True)];group=HEADER;group_cells=group_docs=0
  for i,m in enumerate(docs):
   h,w=len(m),len(m[0])
   if group_docs and (group_docs>=4 or group_cells+h*w>256):
    cases.append((group,False));group=HEADER;group_cells=group_docs=0
   ctor=("R","E.rearrange","einops.rearrange")[i%3]
   code=f"x={expr(m,ctor)}\ny=x\nprint(len(x),y.shape[0],x.shape[1],y.shape[-2],x.shape[-1])\n"
   for row in range(w):
    for col in range(h):
     rr=row if (row+col)%2==0 else row-w;cc=col if (row+col)%2 else col-h
     code+=f"print(int(y[{rr},{cc}]))\n"
   group+=code;group_cells+=h*w;group_docs+=1
  if group_docs:cases.append((group,False))
  cases.append((HEADER+"print(int(R(N.array([[+1,-0]],dtype=N.int64),'h w -> w h')[0,0]))\n",False))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_einops" in data and b"mod py_numpy" not in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    if golden:assert expected==GOLDEN_EXPECTED
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.split())
  e=expr([[1,2,3]])
  for idx in ("3,0","-4,0","0,1","0,-2"):
   code=HEADER+"print(int("+e+"["+idx+"]))\n";src.write_text(code)
   q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and b"IndexError" in q.stderr
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and q.stderr.splitlines()[-1] in z.stderr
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
  for decl in ("import einops\n","import einops as E\n","from einops import rearrange as R\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_einops" not in got;inert+=1
 print(f"PASS {len(docs)+1} pinned matrices + golden, {bins} actual debug+opt binaries/{projections} exact integer projections, {total} stdout bytes SHA{digest.hexdigest()}, 4 reference index errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
