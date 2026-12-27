"""Pinned xarray one-dimensional integral float64 mean, native parity."""
import argparse,hashlib,math,os,random,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('xarray-2026.12.0-py3-none-any.whl', '3fd23e27b7eb5d61d49db8fd6aa533338b97432984969ca39df2c2af9f18e78d'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'), ('pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl', 'fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045'), ('packaging-26.2-py3-none-any.whl', '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e'), ('python_dateutil-2.9.0.post0-py2.py3-none-any.whl', 'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'), ('six-1.17.0-py2.py3-none-any.whl', '4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import xarray as X\nimport xarray\nfrom xarray import DataArray as D\n'
REJECTS=["print(D([],dims=['X']).mean(dim='X').item())\n", "print(D([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],dims=['X']).mean(dim='X').item())\n", "print(D([1, 2.0],dims=['X']).mean(dim='X').item())\n", "print(D([True, 2.0],dims=['X']).mean(dim='X').item())\n", "print(D([0.5],dims=['X']).mean(dim='X').item())\n", "print(D([-1000001.0],dims=['X']).mean(dim='X').item())\n", "print(D([1000001.0],dims=['X']).mean(dim='X').item())\n", "print(D([1e999],dims=['X']).mean(dim='X').item())\n", "print(D([float('nan')],dims=['X']).mean(dim='X').item())\n", "print(D([--1.],dims=['X']).mean(dim='X').item())\n", "print(D([1.+2.],dims=['X']).mean(dim='X').item())\n", "print(D([open('MUST_NOT_EXIST','w').write('x')],dims=['X']).mean(dim='X').item())\n", "v=[1]\nprint(D(v,dims=['X']).mean(dim='X').item())\n", "print(D((1.,2.),dims=['X']).mean(dim='X').item())\n", "print(D([[1.]],dims=['X']).mean(dim='X').item())\n", "print(D([1.],dims='X').mean(dim='X').item())\n", "print(D([1.],dims=('X',)).mean(dim='X').item())\n", "print(D([1.],dims=[]).mean(dim='X').item())\n", "print(D([1.],dims=['X','Y']).mean(dim='X').item())\n", "print(D([1.0],dims=['1x']).mean(dim='1x').item())\n", "print(D([1.0],dims=['x-y']).mean(dim='x-y').item())\n", "print(D([1.0],dims=['é']).mean(dim='é').item())\n", "print(D([1.0],dims=['xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx']).mean(dim='xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx').item())\n", "print(D([1.],dims=[1]).mean(dim='X').item())\n", "print(D([1.]).mean(dim='X').item())\n", "print(D(data=[1.],dims=['X']).mean(dim='X').item())\n", "print(D([1.],coords={'X':[0]},dims=['X']).mean(dim='X').item())\n", "print(D([1.],dims=['X'],name='V').mean(dim='X').item())\n", "print(D([1.],dims=['X']).mean(dim='Y').item())\n", "print(D([1.],dims=['X']).mean().item())\n", "print(D([1.],dims=['X']).mean('X').item())\n", "print(D([1.],dims=['X']).mean(dim=['X']).item())\n", "print(D([1.],dims=['X']).mean(dim='X',skipna=False).item())\n", "print(D([1.],dims=['X']).mean(dim='X',keep_attrs=False).item())\n", "print(D([1.],dims=['X']).mean(dim='X').item(0))\n", "print(D([1.],dims=['X']).mean(dim='X').item(index=0))\n", "print(D([1.],dims=['X']).sum(dim='X').item())\n", "print(D([1.],dims=['X']).item())\n", "print(D([1.],dims=['X']).mean(dim='X'))\n", "a=D([1.],dims=['X'])\nprint(a.mean(dim='X').item())\n", "a=D([1.],dims=['X']).mean(dim='X')\nprint(a.item())\n", 'import xarray as print\nprint(1)\n', 'from xarray import Dataset\nprint(1)\n', 'from xarray import *\nprint(1)\n', "__builtins__=1\nprint(D([1.0, 2.0, 3.0],dims=['X']).mean(dim='X').item())\n", "d='X'\nprint(D([1.],dims=[d]).mean(dim='X').item())\n", "d='X'\nprint(D([1.],dims=['X']).mean(dim=d).item())\n", "print(D([1.],dims=['X']).mean(dim='X').values)\n"]
GOLDEN="import xarray as X\nimport xarray\nfrom xarray import DataArray as D\nprint(D([1.0, 2.0, 3.0],dims=['X']).mean(dim='X').item(),X.DataArray([-1.0, 0.0],dims=['A']).mean(dim='A').item(),xarray.DataArray([-0.0],dims=['Z']).mean(dim='Z').item(),D([-1.0, 1.0],dims=['X']).mean(dim='X').item())\nv=D([1000000.0, -1000000.0, 4.0, 0.0],dims=['X']).mean(dim='X').item()\nprint(v,len(str(v)))\nprint(D([1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0, 1000000.0],dims=['X']).mean(dim='X').item())\n"
GOLDEN_EXPECTED=b'2.0 -0.5 0.0 0.0\n1.0 3\n1000000.0\n'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def ex(values,dimension,ctor):return f"{ctor}({values!r},dims=[{dimension!r}]).mean(dim={dimension!r}).item()"
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("xarray","numpy","pandas","packaging","dateutil","six")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(248)
 docs=[[0.],[-0.],[-0.,-0.],[-1000000.],[1000000.],[-1000000.,1000000.],[-1000000.,999999.],[1000000.]*256,[-1000000.]*256]
 for n in range(1,257):docs.append([r.choice((-0.,0.,float(r.randrange(-1000000,1000001)))) for _ in range(n)])
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-xarray-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import xarray,numpy,pandas,packaging,dateutil,six,sys;mods=(xarray,numpy,pandas,packaging,dateutil,six);assert all(p in m.__file__ for p,m in zip(sys.argv[1:],mods));assert [m.__version__ for m in mods]==['2026.12.0','2.5.5','3.1.2','26.2','2.9.0.post0','1.17.0'] and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  cases=[(GOLDEN,True)]
  for k in range(0,len(docs),32):
   code=HEADER
   for j,values in enumerate(docs[k:k+32],k):
    ctor=("D","X.DataArray","xarray.DataArray")[j%3]
    code+="print("+ex(values,'Dim_'+str(j),ctor)+")\n"
   cases.append((code,False))
  cases.append((HEADER+"print(D([+1.,-0.,-1.],dims=['A']).mean(dim='A').item())\n",False))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_xarray" in data and b"mod py_numpy" not in data and b"mod py_pandas" not in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr
    if golden:assert out.stdout==expected==GOLDEN_EXPECTED
    else:
     got=out.stdout.split();exp=expected.split();assert len(got)==len(exp)
     for x,y in zip(got,exp):
      u,v=float(x),float(y);assert math.isfinite(u) and math.isfinite(v) and struct.pack(">d",u)==struct.pack(">d",v),(u,v)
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
  for decl in ("import xarray\n","import xarray as X\n","from xarray import DataArray as D\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_xarray" not in got;inert+=1
 print(f"PASS {len(docs)+1} pinned arrays + golden, {bins} actual debug+opt binaries/{projections} bit-exact f64 projections, {total} stdout bytes SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
