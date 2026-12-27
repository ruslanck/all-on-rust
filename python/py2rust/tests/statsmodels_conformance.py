"""Pinned statsmodels weighted mean of bounded integral float64 values, exact native parity."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('statsmodels-0.15.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'c6f2bd48915cc9b3b95c3c7f6ac363b6f8aaa38172962ba5f7f6885f0dfe57f2'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'), ('scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218'), ('pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl', 'fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045'), ('patsy-1.0.2-py2.py3-none-any.whl', '37bfddbc58fcf0362febb5f54f10743f8b21dd2aa73dec7e7ef59d1b02ae668a'), ('packaging-26.2-py3-none-any.whl', '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e'), ('python_dateutil-2.9.0.post0-py2.py3-none-any.whl', 'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'), ('six-1.17.0-py2.py3-none-any.whl', '4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import numpy as N\nimport statsmodels.stats.weightstats as W\nimport statsmodels.stats.weightstats\nfrom statsmodels.stats.weightstats import DescrStatsW as D\nfrom statsmodels.stats import weightstats as WW\n'
REJECTS=['print(D([1.0]).mean)\n', 'print(D([1.0],[1.0]).mean)\n', 'print(D([1.0],weights=[1.0],ddof=0).mean)\n', 'print(D(data=[1.0],weights=[1.0]).mean)\n', 'print(D([1.0],weights=[1.0],extra=True).mean)\n', 'print(D([],weights=[]).mean)\n', 'print(D([1.0],weights=[1.0, 2.0]).mean)\n', 'print(D([1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],weights=[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]).mean)\n', 'print(D([1],weights=[1.0]).mean)\n', 'print(D([1.0],weights=[1]).mean)\n', 'print(D([True],weights=[1.0]).mean)\n', 'print(D([1.0],weights=[True]).mean)\n', 'print(D([1.1],weights=[1.0]).mean)\n', 'print(D([1.0],weights=[1.1]).mean)\n', 'print(D([1000001.0],weights=[1.0]).mean)\n', 'print(D([1.0],weights=[1000001.0]).mean)\n', 'print(D([1.0],weights=[0.0]).mean)\n', 'print(D([1.0],weights=[-0.0]).mean)\n', 'print(D([1.0],weights=[-1.0]).mean)\n', 'print(D([1e999],weights=[1.0]).mean)\n', 'print(D([1.0],weights=[1e999]).mean)\n', 'print(D([N.nan],weights=[1.0]).mean)\n', 'print(D([1.0,2.0],weights=N.array([1.0,2.0],dtype=N.int64)).mean)\n', 'print(D(N.array([1.0]),weights=[1.0]).mean)\n', 'print(D(N.array([1.0],dtype=N.float64,copy=True),weights=[1.0]).mean)\n', 'print(D([open("MUST_NOT_EXIST","w").write("x")],weights=[1.0]).mean)\n', 'print(D([[1.0]],weights=[1.0]).mean)\n', 'print(D((1.0,),weights=[1.0]).mean)\n', 'n=1.0\nprint(D([n],weights=[1.0]).mean)\n', 'x=N.array([1.0],dtype=N.float64)\nprint(D(x,weights=[1.0]).mean)\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(x)\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(bool(x))\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(x==x)\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(x is x)\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(x.var)\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(x.mean())\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nx.mean=1.0\n', 'x=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(x+1.0)\n', 'import statsmodels\nprint(1)\n', 'import statsmodels.api as sm\nprint(1)\n', 'from statsmodels.stats.weightstats import DescrStatsW as print\nprint(1)\n', 'from statsmodels.stats.weightstats import *\nprint(1)\n', 'from statsmodels.stats.weightstats import CompareMeans\nprint(1)\n', '__annotations__=D([1.0, 2.0, 3.0],weights=[1.0, 2.0, 3.0])\nprint(1)\n']
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def mat(m,arr):return ('N.array('+repr(m)+',dtype=N.float64)') if arr else repr(m)
def expr(data,weights,ctor='D',a=False,b=False):return f'{ctor}({mat(data,a)},weights={mat(weights,b)})'
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("statsmodels","numpy","scipy","pandas","patsy","packaging","dateutil","six")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(240);docs=[([1.,2.,3.],[1.,2.,3.]),([-0.],[1000000.]),([0.],[1000000.]),([-1000000.,1000000.],[1000000.,1000000.])]
 for n in (1,2,3,7,8,15,16,31,32,63,64,127,128,255,256):
  docs.extend([([-0.]*n,[1.]*n),([1000000.]*n,[1000000.]*n),([-1000000.]*n,[1000000.]*n)])
 for i in range(151):
  n=r.randrange(1,257)
  x=[r.choice((-0.,0.,1.,-1.,-1000000.,1000000.,float(r.randrange(-1000000,1000001)))) for _ in range(n)]
  w=[float(r.randrange(1,1000001)) for _ in range(n)]
  docs.append((x,w))
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-statsmodels-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import statsmodels,numpy,scipy,pandas,patsy,packaging,dateutil,six,sys;from statsmodels.stats.weightstats import DescrStatsW;mods=(statsmodels,numpy,scipy,pandas,patsy,packaging,dateutil,six);assert all(p in m.__file__ for p,m in zip(sys.argv[1:],mods));assert [m.__version__ for m in mods]==['0.15.0','2.5.5','1.18.1','3.1.2','1.0.2','26.2','2.9.0.post0','1.17.0'];assert sys.version_info[:3]==(3,12,16)",*refs],refenv))
  for k in range(0,len(docs),24):
   code=HEADER;values=[]
   for i,(data,weights) in enumerate(docs[k:k+24],k):
    ctor=("D","W.DescrStatsW","statsmodels.stats.weightstats.DescrStatsW","WW.DescrStatsW")[i%4]
    e=expr(data,weights,ctor,bool(i%2),bool(i%3))
    code+=f"x={e}\ny=x\nprint(x.mean,float(y.mean))\n"
    v=data[0] if len(data)==1 else sum(int(x)*int(w) for x,w in zip(data,weights))/sum(map(int,weights))
    values.extend([v,v])
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout.split();assert len(expected)==len(values)
   assert all(struct.pack(">d",float(a))==struct.pack(">d",b) for a,b in zip(expected,values))
   ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_statsmodels" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));got=out.stdout.split();assert not out.stderr and len(got)==len(expected)
    for x,y in zip(got,expected):
     assert math.isfinite(float(x)) and struct.pack(">d",float(x))==struct.pack(">d",float(y)),(x,y)
     projections+=1
    digest.update(out.stdout);total+=len(out.stdout);bins+=1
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
  for decl in ("import statsmodels.stats.weightstats\n","import statsmodels.stats.weightstats as W\n","from statsmodels.stats.weightstats import DescrStatsW as D\n","from statsmodels.stats import weightstats as WW\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_statsmodels" not in got;inert+=1
 print(f"PASS {len(docs)} pinned weighted means/{sum(len(d) for d,w in docs)} cells, {bins} actual debug+opt binaries/{projections} bit-exact f64 projections, {total} stdout bytes SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
