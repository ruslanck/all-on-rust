"""Pinned pandas nullable Int64 Series and skipna wrapping sum: actual native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045'
NP_PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
DU_PIN='a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'
SIX_PIN='4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import pandas as P\nfrom pandas import Series as S\nfrom pandas import Series\n'
FUNS=['P.Series', 'S', 'Series']
REJECTS=["print(len(S([True],dtype='Int64')))\n", "print(len(S([False],dtype='Int64')))\n", "print(len(S([1.0],dtype='Int64')))\n", "print(len(S([[1]],dtype='Int64')))\n", "print(len(S((1,),dtype='Int64')))\n", "print(len(S([1+2],dtype='Int64')))\n", "print(len(S([--1],dtype='Int64')))\n", "print(len(S([+None],dtype='Int64')))\n", "print(len(S([-(1<<63)],dtype='Int64')))\n", "print(len(S([-9223372036854775809],dtype='Int64')))\n", "print(len(S([9223372036854775808],dtype='Int64')))\n", "print(len(S([None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None],dtype='Int64')))\n", 'print(len(S([1])))\n', "print(len(S([1],dtype='int64')))\n", "print(len(S([1],dtype='Float64')))\n", 'print(len(S([1],dtype=P.Int64Dtype())))\n', "print(len(S([1],dtype='Int64',index=[0])))\n", "print(len(S(data=[1],dtype='Int64')))\n", "print(len(S([*[]],dtype='Int64')))\n", "values=[1]\nprint(len(S(values,dtype='Int64')))\n", "print(len(S([open('MUST_NOT_EXIST','w').write('x')],dtype='Int64')))\n", "print(S([1],dtype='Int64'))\n", "print(bool(S([1],dtype='Int64')))\n", "print(S([1],dtype='Int64')[0])\n", "print(S([1],dtype='Int64').dtype)\n", "print(S([1],dtype='Int64').index)\n", "print(S([1],dtype='Int64').sum())\n", "print(S([1],dtype='Int64').sum(skipna=False))\n", "print(S([1],dtype='Int64').sum(skipna=1))\n", "print(S([1],dtype='Int64').sum(skipna=True,min_count=1))\n", "print(S([1],dtype='Int64').sum(True))\n", "print(S([1],dtype='Int64').mean())\n", "print(S([1],dtype='Int64').sum(skipna=True)+1)\n", "print(S([1],dtype='Int64').sum(skipna=True)==1)\n", "print(S([1],dtype='Int64')==S([1],dtype='Int64'))\n", 'print(P.DataFrame())\n', "a=S([1],dtype='Int64')\na[0]=2\n", "a=S([1],dtype='Int64')\na.index=[1]\n", "a=S([1],dtype='Int64')\na.dropna()\n", 'from pandas import Series as print\nprint(1)\n', 'from pandas import *\nprint(1)\n', 'from pandas import DataFrame\nprint(1)\n', "S=1\nprint(len(S([1],dtype='Int64')))\n", "P=1\nprint(len(P.Series([1],dtype='Int64')))\n", "def f(S: int) -> int:\n return int(S([1],dtype='Int64').sum(skipna=True))\nprint(f(0))\n", "x: int=1\n__annotations__=1\nprint(len(S([1],dtype='Int64')))\n", "__annotations__=S([1],dtype='Int64')\nprint(1)\n"]
L=-(1<<63);U=(1<<63)-1
def expr(v,i=0):return f'{FUNS[i%3]}({v!r},dtype="Int64")'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--numpy-reference",type=Path,required=True);p.add_argument("--numpy-reference-dir",type=Path,required=True);p.add_argument("--dateutil-reference",type=Path,required=True);p.add_argument("--dateutil-reference-dir",type=Path,required=True);p.add_argument("--six-reference",type=Path,required=True);p.add_argument("--six-reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();npref=a.numpy_reference_dir.resolve();duref=a.dateutil_reference_dir.resolve();sixref=a.six_reference_dir.resolve()
 for w,d,pin in ((a.reference,ref,PIN),(a.numpy_reference,npref,NP_PIN),(a.dateutil_reference,duref,DU_PIN),(a.six_reference,sixref,SIX_PIN)):verify(w.resolve(),d,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,npref,duref,sixref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 docs=[[],[None],[None]*256,[0],[L],[U],[L,-1,None],[U,1,None],[L,L],[U,U],[L,U,None,L,U],[U]*256,[L]*256,[U,L,None]*85,[None,U,None,L]]
 r=random.Random(229)
 for i in range(160):
  n=r.randrange(0,257)
  docs.append([r.choice((None,L,U,-1,0,1,r.randrange(L,U+1))) for _ in range(n)])
 total=bins=atomics=inert=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-pandas-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import pandas,numpy,dateutil,six,sys,platform,importlib.metadata as m;assert all(root in mod.__file__ for root,mod in zip(sys.argv[1:],(pandas,numpy,dateutil,six)));assert [m.version(x) for x in ('pandas','numpy','python-dateutil','six')]==['3.1.2','2.5.5','2.9.0.post0','1.17.0'];assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,npref,duref,sixref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER
   for j,v in enumerate(batch):
    code+=f"a={expr(v,i+j)}\nb=a\ns=b.sum(skipna=True)\nprint(len(a),s,int(s),str(s),bool(s))\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_pandas" in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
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
  for decl in ("import pandas\n","import pandas as P\n","from pandas import Series\n","from pandas import Series as S\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_pandas" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
