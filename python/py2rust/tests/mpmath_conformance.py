"""Pinned mpmath positive bounded integer square root precision native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='dc4f0ea2304480d4a9a48a94c1020571558ade522b44a6912efac63a586e140f'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import mpmath as M\nfrom mpmath import mp as P, mpf as F, sqrt as R\nfrom mpmath import mp, mpf, sqrt\n'
REJECTS=['print(F(2))\n', 'P.dps=9\nprint(F(2))\n', 'P.dps=18\nprint(F(2))\n', 'P.dps=True\nprint(F(2))\n', 'P.dps=10.0\nprint(F(2))\n', 'P.dps=+10\nprint(F(2))\n', 'P.dps=5+5\nprint(F(2))\n', 'n=10\nP.dps=n\nprint(F(2))\n', 'print(1)\nP.dps=10\nprint(F(2))\n', 'P.dps=17\nP.dps=15\nprint(F(2))\n', 'P.dps=17\nM.mp.dps=10\nprint(F(2))\n', 'P.dps=17\nP.prec=53\nprint(F(2))\n', 'P.dps=17\nprint(P.dps)\n', 'P.dps=17\nprint(M.mp.dps)\n', 'P.dps=17\nprint(P)\n', 'P.dps=17\nprint(F(0))\n', 'P.dps=17\nprint(F(-1))\n', 'P.dps=17\nprint(F(+1))\n', 'P.dps=17\nprint(F(True))\n', 'P.dps=17\nprint(F(1.0))\n', "P.dps=17\nprint(F('1'))\n", 'P.dps=17\nprint(F(1000001))\n', 'P.dps=17\nprint(F(1+2))\n', 'P.dps=17\nn=2\nprint(F(n))\n', 'P.dps=17\nprint(F(2,3))\n', 'P.dps=17\nprint(F(2,prec=20))\n', 'P.dps=17\nprint(F())\n', "P.dps=17\nprint(F(open('MUST_NOT_EXIST','w').write('x')))\n", 'P.dps=17\nprint(R(2))\n', 'P.dps=17\nprint(R(R(F(2))))\n', 'P.dps=17\nprint(R(F(2),prec=20))\n', 'P.dps=17\nprint(R())\n', 'P.dps=17\nprint(F(2)+F(3))\n', 'P.dps=17\nprint(bool(F(2)))\n', 'P.dps=17\nprint(R(F(2))==R(F(2)))\n', 'P.dps=17\na=F(2)\nprint(a is a)\n', 'P.dps=17\nprint(int(F(2)))\n', 'P.dps=17\nprint(float(F(2)))\n', 'P.dps=17\nprint(F(2)._mpf_)\n', 'P.dps=17\na=F(2)\na._mpf_=1\n', 'P.dps=17\nprint(M.sin(F(2)))\n', 'from mpmath import mpf as print\nprint(1)\n', 'from mpmath import *\nprint(1)\n', 'from mpmath import sin\nprint(1)\n', 'P.dps=17\nF=1\nprint(F(2))\n', 'P.dps=17\n__annotations__=F(2)\nprint(1)\n', 'def f()->str:\n return str(F(2))\nP.dps=17\nprint(f())\n']
def verify(wheel,ref):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();verify(a.reference.resolve(),ref)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 r=random.Random(238);nums=[1,2,3,4,9,10,99,100,101,9999,10000,10001,999999,1000000]
 nums += [k*k+d for k in (2,3,9,10,99,100,316,999,1000) for d in (-1,0,1) if 1<=k*k+d<=1000000]
 nums += [r.randrange(1,1000001) for _ in range(75)]
 total=bins=atomics=inert=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-mpmath-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import mpmath,sys,importlib.metadata as m;assert sys.argv[1] in mpmath.__file__;assert m.version('mpmath')=='1.4.1';assert sys.version_info[:3]==(3,12,16)",ref],refenv))
  for prec in range(10,18):
   context=("P.dps","M.mp.dps","mp.dps")[prec%3]
   code=HEADER+f"{context}={prec}\n"
   for j,n in enumerate(nums):
    fun=("F","mpf","M.mpf")[j%3];root=("R","sqrt","M.sqrt")[(j+1)%3]
    code+=f"x={fun}({n})\ny=x\nz={root}(y)\nw=z\nprint(x,str(y),z,str(w))\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_mpmath" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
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
  for decl in ("import mpmath\n","import mpmath as M\n","from mpmath import mp\n","from mpmath import mpf as F\n","from mpmath import sqrt as R\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_mpmath" not in got;inert+=1
 print(f"PASS {len(nums)*8} pinned integer/dps pairs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
