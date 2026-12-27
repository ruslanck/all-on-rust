"""Pinned anytree immutable node ancestry and identity, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('anytree-2.13.0-py3-none-any.whl', '4cbcf10df36b1f1cba131b7e487ff3edafc9d6e932a3c70071b5b768bab901ff')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import anytree as T\nimport anytree\nfrom anytree import Node as N\n'
REJECTS=['a=N()\n', "a=N(name='Root')\n", "a=N('Root',None)\n", "a=N('Root',parent=None,foo=1)\n", "a=N('Root',children=[])\n", "a=N('Root',parent='x')\n", "a=N('Root',parent=N('Other'))\n", "a=N('Root',parent=missing)\n", 'a=N(1)\n', 'a=N(True)\n', "a=N('')\n", "a=N('é')\n", "a=N('x y')\n", "a=N('x-y')\n", "a=N('xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx')\n", "x='Root'\na=N(x)\n", "a=N(open('MUST_NOT_EXIST','w').write('x'))\n", "print(N('Root').name)\n", "if True:\n a=N('Root')\n", "a=N('Root')\nb=N('Branch',parent=a)\nb.parent=None\n", "a=N('Root')\nb=N('Branch',parent=a)\nb.name='New'\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.parent)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(a.children)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.root)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.depth)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(a)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(bool(a))\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(a==1)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(a<b)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.path)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(bool(b.path))\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.path==b.path)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.path is b.path)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.path[64].name)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.path[True].name)\n", "a=N('Root')\nb=N('Branch',parent=a)\ni=0\nprint(b.path[i].name)\n", "a=N('Root')\nb=N('Branch',parent=a)\nprint(b.path[0:1])\n", "a=N('Root')\nb=N('Branch',parent=a)\np=b.path\np[0]=b\n", "a=N('Root')\nb=N('Branch',parent=a)\nfor n in b.path:\n print(n.name)\n", "a=N('Root')\nb=N('Branch',parent=a)\nb.newattr=1\n", 'import anytree as print\nprint(1)\n', 'from anytree import AnyNode\nprint(1)\n', 'from anytree import *\nprint(1)\n', "__annotations__=N('A')\nprint(1)\n", "a=N('Root')\nb=N('Branch',parent=a)\n__annotations__=b.path\nprint(1)\n", "a=N('Root')\nb=N('Branch',parent=a)\n__builtins__=1\nprint(len(b.path))\n", "a=N('Root')\nb=N('Branch',parent=a)\np=b.path\nprint(p+b.path)\n"]
GOLDEN="import anytree as T\nimport anytree\nfrom anytree import Node as N\na=N('Root')\nb=T.Node('Branch',parent=a)\nc=anytree.Node('Leaf',parent=b)\np=c.path\nq=p\nold=a\nprint(len(q),p[0].name,p[-1].name,c.name)\nprint(p[0] is a,c.path[-1] is c,b.path[0] == old)\na=N('New')\nprint(q[0].name,q[0] is old,q[0] is not a,c.path[0] != a)\nd=N('Root',parent=None)\nprint(d.name,d is old,d == old,len(d.path))\na=N('Next',parent=a)\nprint(a.path[0].name,a.path[-1].name,len(a.path))\n"
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 p.add_argument("--anytree-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.anytree_reference_dir.resolve()
 for wheel,pin in PINS:verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 r=random.Random(246)
 docs=[[(None,'Root')], [(None,'Same'),(0,'Child'),(0,'Child'),(1,'Leaf')], [(None,'Root')]+[(i-1,'N'+str(i)) for i in range(1,64)]]
 for i in range(32):
  n=r.randrange(1,25);docs.append([(None if j==0 or r.randrange(5)==0 else r.randrange(j),'Name'+str(r.randrange(8))) for j in range(n)])
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-anytree-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import anytree,sys,importlib.metadata as md;assert sys.argv[1] in anytree.__file__;assert anytree.__version__=='2.12.1' and md.version('anytree')=='2.13.0' and sys.version_info[:3]==(3,12,16)",ref],refenv))
  cases=[GOLDEN];group=HEADER;group_nodes=group_docs=0
  for k,doc in enumerate(docs):
   if group_docs and (group_docs>=4 or group_nodes+len(doc)>64):
    cases.append(group);group=HEADER;group_nodes=group_docs=0
   code="";ancestors=[]
   for i,(parent,name) in enumerate(doc):
    ctor=("N","T.Node","anytree.Node")[(k+i)%3]
    par="" if parent is None and i%2 else ",parent=None" if parent is None else f",parent=n{parent}"
    code+=f"n{i}={ctor}({name!r}{par})\n"
    ancestors.append([i] if parent is None else ancestors[parent]+[i])
    path=ancestors[i];root=path[0]
    code+=f"p=n{i}.path\nq=p\nprint(len(q),q[0].name,q[-1].name,n{i}.name,q[0] is n{root},q[-1] == n{i})\n"
   for j,ancestor in enumerate(ancestors[-1]):
    idx=j if j%2 else j-len(ancestors[-1])
    code+=f"print(p[{idx}].name,p[{idx}] is n{ancestor})\n"
   group+=code;group_nodes+=len(doc);group_docs+=1
  if group_docs:cases.append(group)
  for code in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_anytree" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  e="a=N('Root')\nb=N('Branch',parent=a)\n"
  for idx in ("2","-3"):
   code=HEADER+e+f"print(b.path[{idx}].name)\n";src.write_text(code)
   q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and b"IndexError: tuple index out of range" in q.stderr
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and q.stderr.splitlines()[-1] in z.stderr
  for s in REJECTS+["".join(f"n{i}=N('N{i}')\n" for i in range(65))]:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import anytree\n","import anytree as T\n","from anytree import Node as N\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_anytree" not in got;inert+=1
 print(f"PASS {len(docs)} pinned forests + golden, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 2 reference index errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
