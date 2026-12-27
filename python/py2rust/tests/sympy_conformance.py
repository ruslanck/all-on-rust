"""Pinned SymPy positive bounded polynomial projection, actual native parity; no general CAS."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5'
MP_PIN='a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import sympy as S\nfrom sympy import Symbol as Y\nfrom sympy import Add as A\nfrom sympy import diff as D\nfrom sympy import Symbol, Add, diff\n'
FUNS=['S.Add', 'A', 'Add']
DIFFS=['S.diff', 'D', 'diff']
REJECTS=["print(Y('x'))\n", "x=Y('x')\ny=Y('y')\nprint(x)\n", "x=Y('X')\nprint(x)\n", "x=Y('')\nprint(x)\n", "x=Y('a'*2)\nprint(x)\n", "x=Y('a_123456789012345')\nprint(x)\n", "x=Y('я')\nprint(x)\n", "x=Y('class')\nprint(x)\n", "x=Y('print')\nprint(x)\n", "x=Y('x',positive=True)\nprint(x)\n", "x=Y(name='x')\nprint(x)\n", 'x=Y()\nprint(x)\n', "x=[Y('x')]\nprint(x)\n", "def f()->str:\n return str(Y('x'))\nprint(f())\n", 'print(A(1))\n', 'x=Y("x")\nprint(A())\n', 'x=Y("x")\nprint(A(-1,x))\n', 'x=Y("x")\nprint(A(True,x))\n', 'x=Y("x")\nprint(A(1.0,x))\n', 'x=Y("x")\nprint(A(1000001*x))\n', 'x=Y("x")\nprint(A(-2*x))\n', 'x=Y("x")\nprint(A(x**9))\n', 'x=Y("x")\nprint(A(x**-1))\n', 'x=Y("x")\nprint(A(x**False))\n', 'x=Y("x")\nprint(A(x*2))\n', 'x=Y("x")\nprint(A(x*x))\n', 'x=Y("x")\nprint(A((x+1)**2))\n', 'x=Y("x")\nprint(A(x+1))\n', 'x=Y("x")\nprint(A(x,evaluate=False))\n', 'x=Y("x")\nprint(A(x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x,x))\n', 'x=Y("x")\nc=2\nprint(A(c*x))\n', 'x=Y("x")\nd=2\nprint(A(x**d))\n', 'x=Y("x")\ny=x\nprint(A(x,y))\n', 'x=Y("x")\nprint(A(open(\'MUST_NOT_EXIST\',\'w\').write(\'x\')))\n', 'x=Y("x")\nprint(x**2)\n', 'x=Y("x")\nprint(D(x,x))\n', 'x=Y("x")\nprint(D(A(x),x,2))\n', 'x=Y("x")\nprint(D(A(x),\'x\'))\n', 'x=Y("x")\nprint(D(A(x),x,evaluate=False))\n', 'x=Y("x")\np=A(x)\nprint(p+1)\n', 'x=Y("x")\np=A(x)\nprint(p==p)\n', 'x=Y("x")\nprint(x is x)\n', 'x=Y("x")\nprint(bool(A(0)))\n', 'x=Y("x")\nprint(x.name)\n', 'x=Y("x")\nprint(A(x).args)\n', 'x=Y("x")\nprint(S.expand(A(x)))\n', 'x=Y("x")\nx.name=\'y\'\n', 'x=Y("x")\nprint(S.sympify(\'x\'))\n', 'from sympy import Symbol as print\nprint(1)\n', 'from sympy import *\nprint(1)\n', 'from sympy import sympify\nprint(1)\n', "Y=1\nx=Y('x')\nprint(x)\n", 'x=Y("x")\nA=1\nprint(A(x))\n', 'x=Y("x")\ndef f()->str:\n return str(A(1))\nprint(f())\n', 'x=Y("x")\nz: int=1\n__annotations__=1\nprint(A(x))\n', "__annotations__=Y('x')\nprint(1)\n"]
def expr(terms,i=0,var='x'):
 def mon(d,c):
  if d==0:return str(c)
  v=var if d==1 else f'{var}**{d}'
  return v if c==1 else f'{c}*{v}'
 return FUNS[i%3]+'('+','.join(mon(d,c) for d,c in terms)+')'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--mpmath-reference",type=Path,required=True);p.add_argument("--mpmath-reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();mpref=a.mpmath_reference_dir.resolve()
 for w,d,pin in ((a.reference,ref,PIN),(a.mpmath_reference,mpref,MP_PIN)):verify(w.resolve(),d,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,mpref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 docs=[[(2,2),(1,3),(0,4)],[(8,1),(5,2),(2,1)],[(0,0)],[(1,0)],[(8,1000000)]*32,[(0,1000000)]*32,[(2,2),(2,3),(0,1)]]
 r=random.Random(237)
 for i in range(160):
  docs.append([(r.randrange(0,9),r.choice((0,1,2,1000000,r.randrange(0,1000001)))) for _ in range(r.randrange(1,33))])
 total=bins=atomics=inert=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-sympy-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import sympy,mpmath,sys,importlib.metadata as m;assert sys.argv[1] in sympy.__file__ and sys.argv[2] in mpmath.__file__;assert [m.version(x) for x in ('sympy','mpmath')]==['1.14.0','1.3.0'];assert sys.version_info[:3]==(3,12,16)",ref,mpref],refenv))
  names=('x','alpha','a_1','z9','abcdefghijklmno1')
  for i in range(0,len(docs),24):
   name=names[(i//24)%len(names)]
   batch=docs[i:i+24];code=HEADER+f'x=Y({name!r})\ny=x\nprint(x,str(y))\n'
   for j,terms in enumerate(batch):
    e=expr(terms,i+j,var=('x' if j%2 else 'y'));f=DIFFS[(i+j)%3]
    code+=f"p={e}\nq={f}(p,x)\nprint(p,str(p),q,str(q))\nprint({f}(q,y))\n"
   code+="p=A(1000000*x**8,x**0,0*x)\nprint(p)\n"+"".join("p=D(p,x)\nprint(p)\n" for _ in range(10))
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_sympy" in rust.read_bytes();src.unlink()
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
  for decl in ("import sympy\n","import sympy as S\n","from sympy import Symbol\n","from sympy import Add as A\n","from sympy import diff as D\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_sympy" not in got;inert+=1
 print(f"PASS {len(docs)} pinned polynomials/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
