"""Pinned StandardScaler bounded integral-valued float64 matrices, native parity."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('scikit_learn-1.10.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '56f4186829649828fcad7860ffcb311ec33d3d015943af5ec1909233fd374098'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'), ('scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218'), ('joblib-1.5.3-py3-none-any.whl', '5fc3c5039fc5ca8c0276333a188bbd59d6b7ab37fe6632daa76bc7f9ec18e713'), ('threadpoolctl-3.6.0-py3-none-any.whl', '43a0b8fd5a2928500110039e43a5eed8480b918967083ea48dc3ab9f13c4a7fb'), ('narwhals-2.31.0-py3-none-any.whl', '0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nimport sklearn.preprocessing as P\nimport sklearn.preprocessing\nfrom sklearn.preprocessing import StandardScaler as S\nfrom sklearn import preprocessing as PP\n'
REJECTS=['x=S()\nprint(1)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64))\nprint(1)\n', 'print(S(with_mean=False).fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S(copy=False).fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).fit_transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().partial_fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[2])\n', 'print(S().fit(N.array([],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 2.0], [3.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 2.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0], [1.0]],dtype=N.float64)).transform(N.array([[2.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1]],dtype=N.float64)).transform(N.array([[2.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[True]],dtype=N.float64)).transform(N.array([[2.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.1]],dtype=N.float64)).transform(N.array([[2.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1000001.0]],dtype=N.float64)).transform(N.array([[2.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0]],dtype=N.float64)).transform(N.array([[2.1]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[True])\n', 'print(S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.int64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.int64)).shape[0])\n', 'print(S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]])).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]])).shape[0])\n', 'print(S().fit(N.array([[1e999,2.,3.],[3.,2.,5.]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'print(S().fit(N.array([[open("MUST_NOT_EXIST","w").write("x"),2.,3.],[3.,2.,5.]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(bool(x))\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x==x)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x is x)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x[0,0])\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x.shape)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x.mean_)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(float(x[0]))\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(float(x[0,0,0]))\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(float(x[17,0]))\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\ni=0\nprint(float(x[i,0]))\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(float(x[0,True]))\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nx[0,0]=1.0\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(x+1.0)\n', 'train=N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)\nprint(S().fit(train).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64)).shape[0])\n', 'import sklearn\nprint(1)\n', 'from sklearn.preprocessing import StandardScaler as print\nprint(1)\n', 'from sklearn.preprocessing import MinMaxScaler\nprint(1)\n', 'from sklearn.preprocessing import *\nprint(1)\n', 'x=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(float(x))\n', '__annotations__=S().fit(N.array([[1.0, 2.0, 3.0], [3.0, 2.0, 5.0]],dtype=N.float64)).transform(N.array([[2.0, 2.0, 4.0], [4.0, 2.0, 0.0]],dtype=N.float64))\nprint(1)\n']
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def mat(m):return 'N.array('+repr(m)+',dtype=N.float64)'
def chain(t,v,c='S'):return f'{c}().fit({mat(t)}).transform({mat(v)})'
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 for name in ("sklearn","numpy","scipy","joblib","threadpoolctl","narwhals"):p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in ("sklearn","numpy","scipy","joblib","threadpoolctl","narwhals")]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(239);docs=[([[1.,2.,3.],[3.,2.,5.]],[[2.,2.,4.],[4.,2.,0.]]),([[0.],[-0.]], [[-0.],[0.],[1.]]),([[999999.,-1000000.],[1000000.,-999999.]], [[-1000000.,1000000.],[1000000.,-1000000.]])]
 for i in range(89):
  rows=r.randrange(1,17);cols=r.randrange(1,9);n=r.randrange(1,17)
  centers=[r.choice((-999990,0,999990,r.randrange(-1000000,1000001))) for _ in range(cols)]
  train=[[r.choice([0.,-0.,float(centers[j])]) if i%7==0 else float(max(-1000000,min(1000000,centers[j]+r.randint(-3,3)))) if i%3==0 else float(r.randrange(-1000000,1000001)) for j in range(cols)] for _ in range(rows)]
  test=[[r.choice([0.,-0.,float(centers[j]),float(r.randrange(-1000000,1000001))]) for j in range(cols)] for _ in range(n)]
  docs.append((train,test))
 total=bins=atomics=inert=projections=integers=0;digest=hashlib.sha256();maxrel=0.0
 with tempfile.TemporaryDirectory(prefix="aor-sklearn-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import sklearn,numpy,scipy,joblib,threadpoolctl,narwhals,sys;mods=(sklearn,numpy,scipy,joblib,threadpoolctl,narwhals);assert all(p in m.__file__ for p,m in zip(sys.argv[1:],mods));assert [m.__version__ for m in mods]==['1.10.0','2.5.5','1.18.1','1.5.3','3.6.0','2.31.0'];assert sys.version_info[:3]==(3,12,16)",*refs],refenv))
  for k in range(0,len(docs),8):
   code=HEADER;types=[]
   for i,(train,test) in enumerate(docs[k:k+8],k):
    ctor=("S","P.StandardScaler","sklearn.preprocessing.StandardScaler","PP.StandardScaler")[i%4]
    code+=f"x={chain(train,test,ctor)}\ny=x\nprint(len(x),x.shape[0],y.shape[1],x.shape[-2],y.shape[-1])\n";types.extend([int]*5)
    for row in range(len(test)):
     for col in range(len(test[0])):
      rr=row if (row+col)%2==0 else row-len(test);cc=col if (row+col)%2 else col-len(test[0])
      code+=f"print(float(y[{rr},{cc}]))\n";types.append(float)
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout.split();ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_sklearn" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.split();assert not out.stderr and len(got)==len(expected)==len(types)
    for x,y,t in zip(got,expected,types):
     if t is int:assert x==y;integers+=1
     else:
      a1,b1=float(x),float(y);assert math.isfinite(a1) and math.isfinite(b1) and math.isclose(a1,b1,rel_tol=1e-12,abs_tol=1e-12),(a1,b1)
      if a1==0.0 or b1==0.0:assert struct.pack(">d",a1)==struct.pack(">d",b1),(a1,b1)
      if b1:maxrel=max(maxrel,abs(a1-b1)/abs(b1))
      projections+=1
    digest.update(out.stdout);total+=len(out.stdout);bins+=1
  expr=chain([[1.,2.]],[[2.,3.]])
  for idx,axis,n in (("1,0",0,1),("-2,0",0,1),("0,2",1,2),("0,-3",1,2)):
   code=HEADER+"print(float("+expr+"["+idx+"]))\n";src.write_text(code)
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
  for decl in ("import sklearn.preprocessing\n","import sklearn.preprocessing as P\n","from sklearn.preprocessing import StandardScaler as S\n","from sklearn import preprocessing as PP\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_sklearn" not in got;inert+=1
 print(f"PASS {len(docs)} pinned train/test matrices, {bins} actual debug+opt binaries/{integers} integer/{projections} f64 projections (exact signed zero, max relative {maxrel:.3g}), {total} stdout bytes SHA{digest.hexdigest()}, 4 native bounds, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
