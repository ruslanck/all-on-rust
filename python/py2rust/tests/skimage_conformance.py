"""Pinned skimage RGB-to-gray bounded float64 images, native parity."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('scikit_image-0.26.0-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl', '7df650e79031634ac90b11e64a9eedaf5a5e06fcd09bcd03a34be01745744466'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'), ('scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218'), ('networkx-3.7-py3-none-any.whl', 'e3fd2c13a7814cee3746340d8d7f8598a67f16a58bf47fb7f8793fab6efca1b0'), ('lazy_loader-0.4-py3-none-any.whl', '342aa8e14d543a154047afb4ba8ef17f5563baad3fc610d7b15b213b0f119efc'), ('packaging-26.2-py3-none-any.whl', '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nimport skimage.color as C\nimport skimage.color\nfrom skimage.color import rgb2gray as R\nfrom skimage import color as CC\n'
REJECTS=['print(R(rgb=N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64),channel_axis=-1).shape[0])\n', 'print(R().shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64),1).shape[0])\n', 'print(R(N.array([],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0, 1.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[True, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[-0.1, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.00001, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[5e-324, 0.0, 0.0]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1e999,0.,0.]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[N.nan,0.,0.]]],dtype=N.float64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.int64)).shape[0])\n', 'print(R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]])).shape[0])\n', 'print(R(N.array([[[open("MUST_NOT_EXIST","w").write("x"),0.,0.]]],dtype=N.float64)).shape[0])\n', 'print(R([[[1.,0.,0.]]]).shape[0])\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x)\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(bool(x))\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x==x)\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x is x)\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x[0,0])\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x.shape)\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x.dtype)\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(float(x[0]))\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(float(x[0,0,0]))\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(float(x[17,0]))\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\ni=0\nprint(float(x[i,0]))\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(float(x[0,True]))\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x.shape[2])\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nx[0,0]=1.0\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(x+1.0)\n', 'rgb=N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64)\nprint(R(rgb).shape[0])\n', 'import skimage\nprint(1)\n', 'from skimage.color import rgb2gray as print\nprint(1)\n', 'from skimage.color import gray2rgb\nprint(1)\n', 'from skimage.color import *\nprint(1)\n', 'x=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(float(x))\n', '__annotations__=R(N.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]],dtype=N.float64))\nprint(1)\n']
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def mat(m):return 'N.array('+repr(m)+',dtype=N.float64)'
def expr(v,ctor='R'):return f'{ctor}({mat(v)})'
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("skimage","numpy","scipy","networkx","lazy-loader","packaging")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name.replace('-','_')+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(241);m=sys.float_info.min
 docs=[[[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.],[1.,1.,1.]]],[[[-0.,-0.,-0.],[0.,0.,0.],[0.,m,0.]]],[[[m,0.,0.],[0.,0.,m],[m,m,m]]],[[[0.5,0.5,0.5]]*16]*16]
 for i in range(60):
  h=r.randrange(1,17);w=r.randrange(1,17)
  def channel():
   return r.choice((0.,-0.,1.,m,math.nextafter(1.,0.),math.ldexp(r.random()+0.5,r.randrange(-1021,0)),r.random()))
  docs.append([[[channel() for j in range(3)] for x in range(w)] for y in range(h)])
 total=bins=atomics=inert=projections=integers=0;digest=hashlib.sha256();maxrel=0.0
 with tempfile.TemporaryDirectory(prefix="aor-skimage-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import skimage,numpy,scipy,networkx,lazy_loader,packaging,sys;from skimage.color import rgb2gray;mods=(skimage,numpy,scipy,networkx,lazy_loader,packaging);assert all(p in m.__file__ for p,m in zip(sys.argv[1:],mods));assert [m.__version__ for m in mods]==['0.26.0','2.5.5','1.18.1','3.7','0.4','26.2'];assert sys.version_info[:3]==(3,12,16)",*refs],refenv))
  for k in range(0,len(docs),8):
   code=HEADER;types=[]
   for i,rgb in enumerate(docs[k:k+8],k):
    ctor=("R","C.rgb2gray","skimage.color.rgb2gray","CC.rgb2gray")[i%4]
    code+=f"x={expr(rgb,ctor)}\ny=x\nprint(len(x),x.shape[0],y.shape[1],x.shape[-2],y.shape[-1])\n";types.extend([int]*5)
    for row in range(len(rgb)):
     for col in range(len(rgb[0])):
      rr=row if (row+col)%2==0 else row-len(rgb);cc=col if (row+col)%2 else col-len(rgb[0])
      code+=f"print(float(y[{rr},{cc}]))\n";types.append(float)
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout.split();ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_skimage" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.split();assert not out.stderr and len(got)==len(expected)==len(types)
    for x,y,t in zip(got,expected,types):
     if t is int:assert x==y;integers+=1
     else:
      a1,b1=float(x),float(y);assert math.isfinite(a1) and math.isfinite(b1) and math.isclose(a1,b1,rel_tol=1e-12,abs_tol=1e-323),(a1,b1)
      if a1==0.0 or b1==0.0:assert struct.pack(">d",a1)==struct.pack(">d",b1)==b'\0'*8,(a1,b1)
      if b1:maxrel=max(maxrel,abs(a1-b1)/abs(b1))
      projections+=1
    digest.update(out.stdout);total+=len(out.stdout);bins+=1
  e=expr([[[1.,0.,0.],[0.,1.,0.]]])
  for idx,axis,n in (("1,0",0,1),("-2,0",0,1),("0,2",1,2),("0,-3",1,2)):
   code=HEADER+"print(float("+e+"["+idx+"]))\n";src.write_text(code)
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
  for decl in ("import skimage.color\n","import skimage.color as C\n","from skimage.color import rgb2gray as R\n","from skimage import color as CC\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_skimage" not in got;inert+=1
 print(f"PASS {len(docs)} pinned RGB images, {bins} actual debug+opt binaries/{integers} integer/{projections} f64 projections (exact +zero, max relative {maxrel:.3g}), {total} stdout bytes SHA{digest.hexdigest()}, 4 native bounds, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
