"""Pinned OpenCV uint8 BGR-to-RGB channel swap, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('opencv_python-5.1.0.95-cp37-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl', '63ad2b9e34c8ee4acde30fd93a162bc91f53480273f595667fedb5bb65ce6069'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nimport cv2 as C\nimport cv2\nfrom cv2 import cvtColor as R, COLOR_BGR2RGB as B\n'
REJECTS=['print(R(src=N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),code=B).shape[0])\n', 'print(R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B,dstCn=3).shape[0])\n', 'print(R().shape[0])\n', 'print(R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),4).shape[0])\n', 'print(R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),C.COLOR_RGB2GRAY).shape[0])\n', 'print(R(N.array([],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1, 0, 0, 1]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1, 0, 0]], [[1, 0, 0], [0, 1, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]], [[1, 0, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1.0, 0, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[True, 0, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[-1, 0, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[256, 0, 0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[+1,0,0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[N.nan,0,0]]],dtype=N.uint8),B).shape[0])\n', 'print(R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.int64),B).shape[0])\n', 'print(R(N.array([[[1, 2, 3], [255, 0, 20]]]),B).shape[0])\n', 'print(R(N.array([[[open("MUST_NOT_EXIST","w").write("x"),0,0]]],dtype=N.uint8),B).shape[0])\n', 'print(R([[[1,0,0]]],B).shape[0])\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x)\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(bool(x))\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x==x)\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x is x)\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x[0,0,0])\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x.shape)\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x.dtype)\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(int(x[0]))\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(int(x[0,0]))\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(int(x[17,0,0]))\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\ni=0\nprint(int(x[i,0,0]))\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(int(x[0,True,0]))\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x.shape[3])\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nx[0,0,0]=1\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(x+1)\n', 'bgr=N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8)\nprint(R(bgr,B).shape[0])\n', 'print(B)\n', 'print(B())\n', 'import cv2 as print\nprint(1)\n', 'from cv2 import imread\nprint(1)\n', 'from cv2 import *\nprint(1)\n', 'x=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(int(x))\n', '__annotations__=R(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),B)\nprint(1)\n', 'print(C.cvtColor(N.array([[[1, 2, 3], [255, 0, 20]]],dtype=N.uint8),C.COLOR_BGR2RGB,1))\n']
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def mat(m):return 'N.array('+repr(m)+',dtype=N.uint8)'
def expr(v,ctor='R',color='B'):return f'{ctor}({mat(v)},{color})'
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("opencv","numpy")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(242)
 docs=[[[[1,2,3],[255,0,20]]],[[[0,0,0],[255,255,255],[0,255,0]]],[[[255,0,255]]]]
 for i in range(60):
  h=r.randrange(1,17);w=r.randrange(1,17)
  docs.append([[[r.randrange(256) for j in range(3)] for x in range(w)] for y in range(h)])
 docs.append([[[row*16+col,255-(row*16+col),(row*16+col)^123] for col in range(16)] for row in range(16)])
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-cv2-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import cv2,numpy,sys,importlib.metadata as md;assert all(p in m.__file__ for p,m in zip(sys.argv[1:],(cv2,numpy)));assert cv2.__version__=='5.1.0' and numpy.__version__=='2.5.5' and md.version('opencv-python')=='5.1.0.95';assert cv2.COLOR_BGR2RGB==4 and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  # Keep the original eight-image digest-block ordering, but compile smaller
  # bounded batches so opt-level=3 does not optimize thousands of projections at once.
  batches=[];digest_parts={}
  for block in range(0,len(docs),8):
   start=block;end=min(block+8,len(docs))
   while start<end:
    stop=start+1
    if stop<end and sum(len(m)*len(m[0]) for m in docs[start:stop+1])<=256:stop+=1
    batches.append((start,stop))
    start=stop
  assert [i for k,end in batches for i in range(k,end)]==list(range(len(docs)))
  assert all(end-k<=2 and sum(len(m)*len(m[0]) for m in docs[k:end])<=256 for k,end in batches)
  for k,end in batches:
   code=HEADER
   for i,bgr in enumerate(docs[k:end],k):
    ctor,color=(("R","B"),("C.cvtColor","C.COLOR_BGR2RGB"),("cv2.cvtColor","cv2.COLOR_BGR2RGB"))[i%3]
    code+=f"x={expr(bgr,ctor,color)}\ny=x\nprint(len(x),x.shape[0],y.shape[1],x.shape[2],y.shape[-3],x.shape[-2],y.shape[-1])\n"
    for row in range(len(bgr)):
     for col in range(len(bgr[0])):
      rr=row if (row+col)%2==0 else row-len(bgr);cc=col if (row+col)%2 else col-len(bgr[0])
      for ch in range(3):
       c=ch if (row+col+ch)%2 else ch-3
       code+=f"print(int(y[{rr},{cc},{c}]))\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_cv2" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    digest_parts.setdefault((k//8,level),bytearray()).extend(out.stdout)
    total+=len(out.stdout);bins+=1;projections+=len(out.stdout.split())
  for block in range((len(docs)+7)//8):
   for level in ("0","3"):digest.update(digest_parts[block,level])
  e=expr([[[1,2,3],[4,5,6]]])
  for idx in ("1,0,0","-2,0,0","0,2,0","0,-3,0","0,0,3","0,0,-4"):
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
  for decl in ("import cv2\n","import cv2 as C\n","from cv2 import cvtColor as R\n","from cv2 import COLOR_BGR2RGB as B\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_cv2" not in got;inert+=1
 print(f"PASS {len(docs)} pinned uint8 BGR images, {bins} actual debug+opt binaries/{projections} exact integer projections, {total} stdout bytes SHA{digest.hexdigest()}, 6 native bounds, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
