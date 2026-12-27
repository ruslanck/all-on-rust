"""Pinned sparse bounded signed64 COO coordinate reconstruction, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('sparse-0.19.3-py2.py3-none-any.whl', '0159d6c8c6c99a63ea6ce441044d472b3f1215f89af0e4ed4c6428d5fb17bebb'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'), ('numba-0.68.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '8b33fee239194b9b6cb9b176f3c2563b94e5882fd846748ad0cf960daeee5406'), ('llvmlite-0.50.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'd501e5103076b9a14be885d2574dc2f6793171aa54a853d1244e011d476f1399')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nimport sparse as S\nimport sparse\nfrom sparse import COO as C\n'
REJECTS=['print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense(1).shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense(order="C").shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64),fill_value=0).todense().shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64),fill_value=1).todense().shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64),idx_dtype=N.int64).todense().shape[0])\n', 'print(C.from_numpy().todense().shape[0])\n', 'print(C.from_numpy(x=N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[1], [1, 2]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1], [1]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[1.0]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[True]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[9223372036854775808]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[-9223372036854775809]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[--1]],dtype=N.int64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.float64)).todense().shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]])).todense().shape[0])\n', "print(C.from_numpy(N.array([[open('MUST_NOT_EXIST','w').write('x')]],dtype=N.int64)).todense().shape[0])\n", 'print(C.from_numpy([[1,2]]).todense().shape[0])\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(bool(x))\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x==x)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x is x)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x[0,0])\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x.shape)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x.dtype)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x.tolist())\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(int(x[0]))\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(int(x[0,0,0]))\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(int(x[17,0]))\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\ni=0\nprint(int(x[i,0]))\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(int(x[0,True]))\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x.shape[2])\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nx[0,0]=1\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x+1)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64))\nprint(x.todense().shape[0])\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).nnz)\n', 'arr=N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)\nprint(C.from_numpy(arr).todense().shape[0])\n', 'print(C().todense())\n', 'import sparse as int\nprint(1)\n', 'from sparse import DOK\nprint(1)\n', 'from sparse import *\nprint(1)\n', '__annotations__=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(1)\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(int(x))\n', 'print(C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).reshape((3,2)).todense().shape[0])\n', 'x=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\nprint(x[0:1])\n']
GOLDEN='import numpy as N\nimport sparse as S\nimport sparse\nfrom sparse import COO as C\nx=C.from_numpy(N.array([[0, 2, 0], [4, 0, -6]],dtype=N.int64)).todense()\ny=x\nprint(len(x),y.shape[0],x.shape[-1])\nprint(int(x[0,0]),int(x[0,1]),int(y[-1,0]),int(y[-1,-1]))\nprint(int(S.COO.from_numpy(N.array([[-9223372036854775808, 9223372036854775807]],dtype=N.int64)).todense()[0,0]),int(sparse.COO.from_numpy(N.array([[-9223372036854775808, 9223372036854775807]],dtype=N.int64)).todense()[0,-1]))\nprint(sparse.COO.from_numpy(N.array([[0], [0], [0]],dtype=N.int64)).todense().shape[0],int(C.from_numpy(N.array([[0], [0], [0]],dtype=N.int64)).todense()[-1,0]))\n'
GOLDEN_EXPECTED=b'2 2 3\n0 2 4 -6\n-9223372036854775808 9223372036854775807\n3 0\n'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def mat(m):return 'N.array('+repr(m)+',dtype=N.int64)'
def expr(v,ctor='C'):return f"{ctor}.from_numpy({mat(v)}).todense()"
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("sparse","numpy","numba","llvmlite")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(251);lo=-(1<<63);hi=(1<<63)-1
 docs=[[[0]],[[lo,hi,0,-1]],[[0],[hi],[0],[-1]],[[0]*16 for _ in range(16)],[[row*16+col for col in range(16)] for row in range(16)]]
 for i in range(32):
  h=r.randrange(1,17);w=r.randrange(1,17)
  docs.append([[r.choice((lo,hi,0,0,0,-1,r.randrange(lo,hi+1))) for _ in range(w)] for _ in range(h)])
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-sparse-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import sparse,numpy,numba,llvmlite,sys;mods=(sparse,numpy,numba,llvmlite);assert all(p in m.__file__ for p,m in zip(sys.argv[1:],mods));assert [m.__version__ for m in mods]==['0.19.3','2.5.5','0.68.1','0.50.0'] and sparse.COO.__module__.startswith('sparse.numba_backend.') and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  # Independent actual COO-coordinate verification on the exact synthetic matrices.
  probe="import sparse,numpy as np\nfor m in "+repr(docs)+":\n x=np.array(m,dtype=np.int64);c=sparse.COO.from_numpy(x);v=[(i,j,m[i][j]) for i in range(len(m)) for j in range(len(m[0])) if m[i][j]!=0]\n assert c.shape==x.shape and c.dtype==np.int64 and c.nnz==len(v) and c.fill_value==0 and c.coords.tolist()==[[a[0] for a in v],[a[1] for a in v]] and c.data.tolist()==[a[2] for a in v] and c.todense().tolist()==m\n"
  src.write_text(probe);ok(run([sys.executable,"-S",src],refenv))
  cases=[(GOLDEN,True)];group=HEADER;group_cells=group_docs=0
  for i,m in enumerate(docs):
   h,w=len(m),len(m[0])
   if group_docs and (group_docs>=4 or group_cells+h*w>256):
    cases.append((group,False));group=HEADER;group_cells=group_docs=0
   ctor=("C","S.COO","sparse.COO")[i%3]
   code=f"x={expr(m,ctor)}\ny=x\nprint(len(x),y.shape[0],x.shape[1],y.shape[-2],x.shape[-1])\n"
   for row in range(h):
    for col in range(w):
     rr=row if (row+col)%2==0 else row-h;cc=col if (row+col)%2 else col-w
     code+=f"print(int(y[{rr},{cc}]))\n"
   group+=code;group_cells+=h*w;group_docs+=1
  if group_docs:cases.append((group,False))
  cases.append((HEADER+"print(int(C.from_numpy(N.array([[+1,-0]],dtype=N.int64)).todense()[0,0]))\n",False))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_sparse" in data and b"mod py_numpy" not in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    if golden:assert expected==GOLDEN_EXPECTED
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.split())
  e=expr([[1,0,3]])
  for idx in ("1,0","-2,0","0,3","0,-4"):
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
  for decl in ("import sparse\n","import sparse as S\n","from sparse import COO as C\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_sparse" not in got;inert+=1
 print(f"PASS {len(docs)+1} pinned matrices + golden, {bins} actual debug+opt binaries/{projections} exact integer projections, {total} stdout bytes SHA{digest.hexdigest()}, 4 reference index errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
