"""Pinned joblib bounded sequential ordered task array, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('joblib-1.5.3-py3-none-any.whl', '5fc3c5039fc5ca8c0276333a188bbd59d6b7ab37fe6632daa76bc7f9ec18e713')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import joblib as J\nimport joblib\nfrom joblib import Parallel as P, delayed as L\n'
REJECTS=['def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=2)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=-1)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=True)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=+1)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P()(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(1)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1,backend="threading")(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1,prefer="threads")(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1,return_as="generator")(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1,verbose=0)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc, pure=True)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x= x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x+1) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(1) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x,x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)() for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(lambda x:x)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(abs)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [1, 2, 3] if x))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [1, 2, 3] for y in [1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in (1, 2, 3)))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in range(3)))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x,y in [(1,2)]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)([L(inc)(x) for x in [1,2,3]]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [True]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [1.0]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [1000001]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [-1000001]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]))\n', "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [open('MUST_NOT_EXIST','w').write('x')]))\n", 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [1+2]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(x) for x in [--1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nv=[1,2,3]\nprint(P(n_jobs=1)(L(inc)(x) for x in v))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(L) for L in [1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(inc) for inc in [1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(int) for int in [1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1)(L(inc)(J) for J in [1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\np=P(n_jobs=1)\nprint(p(L(inc)(x) for x in [1]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nt=L(inc)\nprint(P(n_jobs=1)(t(x) for x in [1]))\n', 'def f(x:int)->int:\n return x*2\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int)->int:\n return 1+x\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int)->int:\n return x+1000001\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int)->int:\n return x+True\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int)->int:\n y=x+1\n return y\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int,y:int)->int:\n return x+y\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:float)->float:\n return x+1.0\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int,/)->int:\n return x+1\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'def f(x:int)->int:\n return x+x\nprint(P(n_jobs=1)(L(f)(x) for x in [1]))\n', 'from joblib import dump\nprint(1)\n', 'import joblib as int\nprint(1)\n', 'from joblib import *\nprint(1)\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\n__builtins__=1\nprint(P(n_jobs=1)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nn=1\nprint(P(n_jobs=n)(L(inc)(x) for x in [1, 2, 3]))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(P(n_jobs=1,timeout=1)(L(inc)(x) for x in [1, 2, 3]))\n']
GOLDEN='import joblib as J\nimport joblib\nfrom joblib import Parallel as P, delayed as L\ndef inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nx=42\na=P(n_jobs=1)(L(inc)(x) for x in [1, 2, 3])\nb=a\nprint(a,len(b),b[-1],bool(b),x)\nprint(J.Parallel(n_jobs=1)(J.delayed(plus)(x) for x in [-1000000, 0, 1000000]))\ne=joblib.Parallel(n_jobs=1)(joblib.delayed(inc)(x) for x in [])\nprint(e,len(e),bool(e))\nprint(P(n_jobs=1)(L(inc)(x) for x in [1000000, -1000000, 0]))\n'
GOLDEN_EXPECTED=b'[2, 3, 4] 3 4 True 42\n[-2000000, -1000000, 0]\n[] 0 False\n[1000001, -999999, 1]\n'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def expr(values,callback='inc',parallel='P',delayed='L',target='x'):
 return f"{parallel}(n_jobs=1)({delayed}({callback})({target}) for {target} in {values!r})"
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 p.add_argument("--joblib-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.joblib_reference_dir.resolve()
 for wheel,pin in PINS:verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(253);docs=[(-1000000,[-1000000,-1,0,1,1000000]),(1000000,[-1000000,-1,0,1,1000000]),(0,[])]
 for n in range(257):
  docs.append((r.randrange(-1000000,1000001),[r.choice((-1000000,0,1000000,r.randrange(-1000000,1000001))) for _ in range(n)]))
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-joblib-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import joblib,sys,importlib.metadata as md;assert sys.argv[1] in joblib.__file__;assert joblib.__version__==md.version('joblib')=='1.5.3' and sys.version_info[:3]==(3,12,16)",ref],refenv))
  cases=[(GOLDEN,True)]
  for k in range(0,len(docs),16):
   code=HEADER
   for i,(delta,values) in enumerate(docs[k:k+16],k):
    code+=f"def f{i}(x:int)->int:\n return x+{delta}\n"
   for i,(delta,values) in enumerate(docs[k:k+16],k):
    parallel,delayed=(("P","L"),("J.Parallel","J.delayed"),("joblib.Parallel","joblib.delayed"))[i%3]
    call=expr(values,f'f{i}',parallel,delayed,'i')
    code+=f"v={call}\na=v\nprint(v,len(a),bool(v))\n"
    if values:code+="print(v[0],a[-1])\n"
   cases.append((code,False))
  cases.append((HEADER+"def f(x:int)->int:\n return x + +1\nprint(P(n_jobs=1)(L(f)(x) for x in [+1,-0,-1]))\n",False))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_joblib" in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    if golden:assert expected==GOLDEN_EXPECTED
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  for idx in ("1","-2"):
   code=HEADER+"def f(x:int)->int:\n return x+1\nprint(P(n_jobs=1)(L(f)(x) for x in [1])["+idx+"])\n";src.write_text(code)
   q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and b"IndexError: list index out of range" in q.stderr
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
  for decl in ("import joblib\n","import joblib as J\n","from joblib import Parallel as P, delayed as L\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_joblib" not in got;inert+=1
 print(f"PASS {len(docs)+1} pinned callback lists + golden, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 2 reference index errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
