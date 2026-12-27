"""Pinned PyArrow int64 validity bitmap and read-only list: actual native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='c718bf97a92a6dea97fd1062c3b9f9e2e83cb9cc926e752289fa4ffff41738f9'
NP_PIN='704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import pyarrow as P\nfrom pyarrow import array as A\nfrom pyarrow import int64 as I\n'
FUNS=['P.array', 'A']
REJECTS=['print(len(A([True],type=I())))\n', 'print(len(A([False],type=I())))\n', 'print(len(A([1.0],type=I())))\n', 'print(len(A([[1]],type=I())))\n', 'print(len(A((1,),type=I())))\n', 'print(len(A([1+2],type=I())))\n', 'print(len(A([--1],type=I())))\n', 'print(len(A([+None],type=I())))\n', 'print(len(A([-(1<<63)],type=I())))\n', 'print(len(A([-9223372036854775809],type=I())))\n', 'print(len(A([9223372036854775808],type=I())))\n', 'print(len(A([None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None],type=I())))\n', 'print(len(A([1])))\n', "print(len(A([1],type='int64')))\n", 'print(len(A([1],type=I)))\n', 'print(len(A([1],type=I(1))))\n', 'print(len(A([1],type=I(foo=True))))\n', 'print(len(A([1],type=P.int32())))\n', 'print(len(A([1],type=I(),mask=[False])))\n', 'print(len(A([1],type=I(),size=1)))\n', 'print(len(A([1],I())))\n', 'print(len(A(obj=[1],type=I())))\n', 'print(len(A([*[]],type=I())))\n', 'values=[1]\nprint(len(A(values,type=I())))\n', "print(len(A([open('MUST_NOT_EXIST','w').write('x')],type=I())))\n", 'print(A([1],type=I()))\n', 'print(bool(A([1],type=I())))\n', 'print(A([1],type=I())[0])\n', 'print(A([1],type=I()).type)\n', 'print(A([1],type=I()).null_count)\n', "print(A([1],type=I()).to_pylist(maps_as_pydicts='strict'))\n", 'print(A([1],type=I()).to_pylist(1))\n', 'print(A([1],type=I()).to_numpy())\n', 'print(A([1],type=I()).to_pylist()[:])\n', 'print(A([1],type=I()).to_pylist()[False])\n', 'print(A([1],type=I()).to_pylist()[0]+1)\n', 'print(A([1],type=I()).to_pylist()[0]==1)\n', 'print(A([1],type=I()).to_pylist()[0]==None)\n', 'print(A([1],type=I()).to_pylist()==A([1],type=I()).to_pylist())\n', 'print(A([1],type=I())==A([1],type=I()))\n', 'print(P.table({}))\n', 'print(I())\n', 'print(I)\n', 'a=A([1],type=I())\na[0]=2\n', 'a=A([1],type=I())\na.type=I()\n', 'a=A([1],type=I()).to_pylist()\na[0]=2\n', 'a=A([1],type=I()).to_pylist()\na.append(2)\n', 'from pyarrow import array as print\nprint(1)\n', 'from pyarrow import *\nprint(1)\n', 'from pyarrow import table\nprint(1)\n', 'A=1\nprint(len(A([1],type=I())))\n', 'I=1\nprint(len(A([1],type=I())))\n', 'P=1\nprint(len(P.array([1],type=I())))\n', 'def f(A: int) -> int:\n return len(A([1],type=I()))\nprint(f(0))\n', 'x: int=1\n__annotations__=1\nprint(len(A([1],type=I())))\n', '__annotations__=A([1],type=I())\nprint(1)\n', 'for x in A([1],type=I()):\n print(x)\n']
L=-(1<<63);U=(1<<63)-1
def expr(v,i=0):return f'{FUNS[i%2]}({v!r},type='+('I()' if i%2 else 'P.int64()')+')'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--numpy-reference",type=Path,required=True);p.add_argument("--numpy-reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();npref=a.numpy_reference_dir.resolve()
 for w,d,pin in ((a.reference,ref,PIN),(a.numpy_reference,npref,NP_PIN)):verify(w.resolve(),d,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,npref))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1"}
 docs=[[],[None],[None]*256,[0],[L],[U],[L,-1,None],[U,1,None],[L,L],[U,U],[L,U,None,L,U],[U]*256,[L]*256,[None,U,None,L]]
 for n in (1,7,8,9,15,16,17,31,32,33,63,64,65,127,128,129,255,256):
  docs.extend([[None if i%2 else i for i in range(n)], [None if i%8 in (0,7) else -i for i in range(n)]])
 r=random.Random(231)
 for i in range(160):
  n=r.randrange(0,257)
  docs.append([r.choice((None,L,U,-1,0,1,r.randrange(L,U+1))) for _ in range(n)])
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-pyarrow-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import pyarrow,numpy,sys,platform,importlib.metadata as m;assert sys.argv[1] in pyarrow.__file__ and sys.argv[2] in numpy.__file__;assert [m.version(x) for x in ('pyarrow','numpy')]==['26.0.1','2.5.5'];assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,npref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER
   for j,v in enumerate(batch):
    code+=f"a={expr(v,i+j)}\nb=a\nitems=b.to_pylist()\nprint(len(a),items,len(items),bool(items))\n"
    if v:
     code+="print(items[0],items[-1],str(items[-1]),bool(items[0]),items[0] is None,None is not items[-1])\n"
     if v[0] is not None:code+="print(int(items[0]))\n"
    code+="for c in items:\n print(c,bool(c),c is None)\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_pyarrow" in rust.read_bytes() and b"mod py_polars" not in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  errors=[f'print({expr([])}.to_pylist()[0])',f'print({expr([0])}.to_pylist()[-2])',f'print({expr([0])}.to_pylist()[{(1<<127)-1}])',f'print(int({expr([None])}.to_pylist()[0]))']
  for s in errors:
   src.write_text(HEADER+s+"\n");q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and (b"IndexError:" in q.stderr or b"TypeError:" in q.stderr)
   detail=q.stderr.splitlines()[-1];ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021",rust,"-o",exe]));got=run([exe],{"PATH":""});assert got.returncode!=0 and not got.stdout and detail in got.stderr;failures+=1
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
  for decl in ("import pyarrow\n","import pyarrow as P\n","from pyarrow import array\n","from pyarrow import array as A\n","from pyarrow import int64\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_pyarrow" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} runtime IndexError/TypeError refs, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
