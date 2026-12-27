"""Pinned Polars nullable Int64 Series sum and read-only list: actual native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='892770de126ceb0233e7dee9084c69bd49dd3c8939f90c4a53eb7b5dc735d60f'
RUNTIME_PIN='4e5aea725db862ebbaf7f54511d0b2a89b40c8e8fcf6b4ba8cd61331579c9ba9'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import polars as P\nfrom polars import Series as S\nfrom polars import Int64 as I\n'
FUNS=['P.Series', 'S']
REJECTS=['print(len(S([True],dtype=I)))\n', 'print(len(S([False],dtype=I)))\n', 'print(len(S([1.0],dtype=I)))\n', 'print(len(S([[1]],dtype=I)))\n', 'print(len(S((1,),dtype=I)))\n', 'print(len(S([1+2],dtype=I)))\n', 'print(len(S([--1],dtype=I)))\n', 'print(len(S([+None],dtype=I)))\n', 'print(len(S([-(1<<63)],dtype=I)))\n', 'print(len(S([-9223372036854775809],dtype=I)))\n', 'print(len(S([9223372036854775808],dtype=I)))\n', 'print(len(S([None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None],dtype=I)))\n', 'print(len(S([1])))\n', "print(len(S([1],dtype='Int64')))\n", 'print(len(S([1],dtype=P.Int32)))\n', "print(len(S([1],dtype=I,name='x')))\n", 'print(len(S(values=[1],dtype=I)))\n', "print(len(S('x',[1],dtype=I)))\n", 'print(len(S([*[]],dtype=I)))\n', 'values=[1]\nprint(len(S(values,dtype=I)))\n', "print(len(S([open('MUST_NOT_EXIST','w').write('x')],dtype=I)))\n", 'print(S([1],dtype=I))\n', 'print(bool(S([1],dtype=I)))\n', 'print(S([1],dtype=I)[0])\n', 'print(S([1],dtype=I).dtype)\n', 'print(S([1],dtype=I).sum(skipna=True))\n', 'print(S([1],dtype=I).sum(1))\n', 'print(S([1],dtype=I).to_list(1))\n', 'print(S([1],dtype=I).mean())\n', 'print(S([1],dtype=I).to_list()[:])\n', 'print(S([1],dtype=I).to_list()[False])\n', 'print(S([1],dtype=I).to_list()[0]+1)\n', 'print(S([1],dtype=I).to_list()[0]==1)\n', 'print(S([1],dtype=I).to_list()[0]==None)\n', 'print(S([1],dtype=I).to_list()==S([1],dtype=I).to_list())\n', 'print(S([1],dtype=I)==S([1],dtype=I))\n', 'print(P.DataFrame())\n', 'print(I())\n', 'print(I)\n', 'a=S([1],dtype=I)\na[0]=2\n', "a=S([1],dtype=I)\na.name='x'\n", 'a=S([1],dtype=I).to_list()\na[0]=2\n', 'a=S([1],dtype=I).to_list()\na.append(2)\n', 'from polars import Series as print\nprint(1)\n', 'from polars import *\nprint(1)\n', 'from polars import DataFrame\nprint(1)\n', 'S=1\nprint(len(S([1],dtype=I)))\n', 'I=1\nprint(len(S([1],dtype=I)))\n', 'P=1\nprint(len(P.Series([1],dtype=I)))\n', 'def f(S: int) -> int:\n return S([1],dtype=I).sum()\nprint(f(0))\n', 'x: int=1\n__annotations__=1\nprint(len(S([1],dtype=I)))\n', '__annotations__=S([1],dtype=I)\nprint(1)\n', 'for x in S([1],dtype=I):\n print(x)\n']
L=-(1<<63);U=(1<<63)-1
def expr(v,i=0):return f'{FUNS[i%2]}({v!r},dtype='+('I' if i%2 else 'P.Int64')+')'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--reference-dir",type=Path,required=True);p.add_argument("--runtime-reference",type=Path,required=True);p.add_argument("--runtime-reference-dir",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.reference_dir.resolve();rt=a.runtime_reference_dir.resolve()
 for w,d,pin in ((a.reference,ref,PIN),(a.runtime_reference,rt,RUNTIME_PIN)):verify(w.resolve(),d,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",POLARS_MAX_THREADS="1")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,(ref,rt))),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","POLARS_MAX_THREADS":"1"}
 docs=[[],[None],[None]*256,[0],[L],[U],[L,-1,None],[U,1,None],[L,L],[U,U],[L,U,None,L,U],[U]*256,[L]*256,[U,L,None]*85,[None,U,None,L]]
 r=random.Random(230)
 for i in range(160):
  n=r.randrange(0,257)
  docs.append([r.choice((None,L,U,-1,0,1,r.randrange(L,U+1))) for _ in range(n)])
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-polars-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import polars,_polars_runtime_32,sys,platform,importlib.metadata as m;assert sys.argv[1] in polars.__file__ and sys.argv[2] in _polars_runtime_32.__file__;assert [m.version(x) for x in ('polars','polars-runtime-32')]==['2.2.0','2.2.0'];assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref,rt],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER
   for j,v in enumerate(batch):
    code+=f"a={expr(v,i+j)}\nb=a\nitems=b.to_list()\nprint(len(a),a.sum(),items,len(items),bool(items))\n"
    if v:
     code+="print(items[0],items[-1],str(items[-1]),bool(items[0]),items[0] is None,None is not items[-1])\n"
     if v[0] is not None:code+="print(int(items[0]))\n"
    code+="for c in items:\n print(c,bool(c),c is None)\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_polars" in rust.read_bytes() and b"mod py_pandas" not in rust.read_bytes() and b"mod py_numpy" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  errors=[f'print({expr([])}.to_list()[0])',f'print({expr([0])}.to_list()[-2])',f'print({expr([0])}.to_list()[{(1<<127)-1}])',f'print(int({expr([None])}.to_list()[0]))']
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
  for decl in ("import polars\n","import polars as P\n","from polars import Series\n","from polars import Series as S\n","from polars import Int64\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_polars" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} runtime IndexError/TypeError refs, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
