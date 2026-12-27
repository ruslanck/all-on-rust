"""Pinned llvmlite IntType spelling/width only; actual native parity, no LLVM execution."""
import argparse,hashlib,os,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='d501e5103076b9a14be885d2574dc2f6793171aa54a853d1244e011d476f1399'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import llvmlite.ir as I\nimport llvmlite.ir\nfrom llvmlite import ir as R\nfrom llvmlite.ir import IntType as T\nfrom llvmlite.ir import IntType\n'
FUNS=['I.IntType', 'llvmlite.ir.IntType', 'R.IntType', 'T', 'IntType']
REJECTS=['print(T(0))\n', 'print(T(-1))\n', 'print(T(1025))\n', 'print(T(True))\n', 'print(T(False))\n', 'print(T(1.0))\n', "print(T('1'))\n", 'print(T(1+2))\n', 'print(T(++1))\n', 'print(T(-(-1)))\n', 'print(T())\n', 'print(T(width=8))\n', 'print(T(8,16))\n', "print(T(open('MUST_NOT_EXIST','w').write('x')))\n", 'n=8\nprint(T(n))\n', 'print(T(8).as_pointer())\n', 'print(T(8).is_pointer)\n', 'print(T(8).get_abi_size())\n', 'print(bool(T(8)))\n', 'print(len(T(8)))\n', 'print(T(8)==T(8))\n', 'print(T(8) is T(8))\n', 'print(I.FunctionType(T(8),[]))\n', 'print(I.Module())\n', 't=T(8)\nt.width=16\n', 't=T(8)\nprint(t[0])\n', 'print(T)\n', 'import llvmlite\nprint(1)\n', 'import llvmlite.binding\nprint(1)\n', 'from llvmlite import binding\nprint(1)\n', 'from llvmlite.ir import FunctionType\nprint(1)\n', 'from llvmlite.ir import *\nprint(1)\n', 'from llvmlite.ir import IntType as print\nprint(1)\n', 'T=1\nprint(T(8))\n', 'I=1\nprint(I.IntType(8))\n', 'def f(T: int) -> int:\n return T(8).width\nprint(f(0))\n', 'x: int=1\n__annotations__=1\nprint(T(8))\n', '__annotations__=T(8)\nprint(1)\n']
def expr(n,i=0):return f'{FUNS[i%5]}({n})'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();verify(a.reference.resolve(),ref,PIN)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","LLVMLITE"))};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 docs=list(range(1,1025))
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-llvmlite-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import llvmlite,llvmlite.ir,sys,platform,importlib.metadata as m;assert sys.argv[1] in llvmlite.__file__;assert m.version('llvmlite')=='0.50.0';assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux';assert 'llvmlite.binding' not in sys.modules",ref],refenv))
  for i in range(0,len(docs),256):
   batch=docs[i:i+256];code=HEADER
   for j,n in enumerate(batch):
    code+=f"t={expr(n,i+j)}\nu=t\nprint(t,str(u),u.width)\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_llvmlite" in rust.read_bytes() and b"mod py_numba" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  src.write_text(HEADER+"print(T(-1))\n");q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and b"AssertionError" in q.stderr;failures+=1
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
  for decl in ("import llvmlite.ir\n","import llvmlite.ir as I\n","from llvmlite import ir\n","from llvmlite.ir import IntType\n","from llvmlite.ir import IntType as T\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_llvmlite" not in got;inert+=1
 print(f"PASS {len(docs)} pinned widths/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} safe AssertionError reference, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
