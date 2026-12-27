"""Pinned treelib insertion-order child snapshots and stable identity, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('treelib-1.8.0-py3-none-any.whl', '5235d1ebf988c5026f26ce6e5e0cd470007f16d4978185f5c9b3eee8a25aef81'), ('six-1.17.0-py2.py3-none-any.whl', '4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import treelib as T\nimport treelib\nfrom treelib import Tree as R\n'
REJECTS=['t=R(tree=None)\n', 't=R(None)\n', 'print(R())\n', 't=R()\nt.create_node()\n', "t=R()\nt.create_node('Root')\n", "t=R()\nt.create_node(tag='Root',identifier='R')\n", "t=R()\nt.create_node('Root','R',None)\n", "t=R()\nt.create_node('Root','R',data=None)\n", "t=R()\nt.create_node(1,'R')\n", "t=R()\nt.create_node(True,'R')\n", "t=R()\nt.create_node('Root',None)\n", "t=R()\nt.create_node('Root','')\n", "t=R()\nt.create_node('é','R')\n", "t=R()\nt.create_node('x y','R')\n", "t=R()\nt.create_node('Root','x-y')\n", "t=R()\nt.create_node('Root','xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx')\n", "t=R()\nn='Root'\nt.create_node(n,'R')\n", "t=R()\nt.create_node(open('MUST_NOT_EXIST','w').write('x'),'R')\n", "t=R()\nprint(t.create_node('Root','R'))\n", "t=R()\nif True:\n t.create_node('Root','R')\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nt.create_node('Leaf','L',parent=a)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\np='R'\nt.create_node('Leaf','L',parent=p)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t.children(nid='R'))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t.children('R','B'))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\ni='R'\nprint(len(t.children(i)))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t.children(1))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t.children('R'))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(bool(t))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t==t)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t is t)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(a)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(bool(a))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(a=='Root')\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(a<b)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(a.data)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\na.tag='new'\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\na.identifier='new'\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t.root)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nt.remove_node('B')\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nprint(t.get_node('B'))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nx.append(b)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nx[0]=a\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(x[64].tag)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(x[True].identifier)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\ni=0\nprint(x[i].tag)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(x[0:1])\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(bool(x))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(x==x)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(x is x)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nfor x in t.children('R'):\n print(x.tag)\n", 'import treelib as print\nprint(1)\n', 'from treelib import Node\nprint(1)\n', 'from treelib import *\nprint(1)\n', '__annotations__=R()\nprint(1)\n', "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\n__annotations__=t.children('R')\nprint(1)\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\n__builtins__=1\nprint(len(t))\n", "t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nx=t.children('R')\nprint(x+x)\n"]
GOLDEN="import treelib as T\nimport treelib\nfrom treelib import Tree as R\nt=R()\na=t\nr=a.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\nold=t.children('R')\nc=a.create_node('Aye','A',parent='R')\nnow=a.children('R')\nprint(len(t),len(old),len(now),old[0].tag,now[-1].identifier)\nprint(old[0] is b,now[0] == b,now[-1] is c,len(t.children('B')))\na.create_node('Leaf','L',parent='B')\nprint(len(t),len(old),t.children('B')[0].tag,t.children('B')[-1].identifier)\nu=T.Tree()\nx=u.create_node('Bee','B',parent=None)\nprint(x.tag,x.identifier,x is not b,x != b,len(u))\nt=treelib.Tree()\nprint(len(t),len(a),now[0].tag)\n"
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
 names=("treelib","six")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 r=random.Random(247)
 docs=[[(None,'Root')], [(None,'Same'),(0,'Child'),(0,'Child'),(1,'Leaf')], [(None,'Root')]+[(0,'N'+str(i)) for i in range(1,64)]]
 for i in range(32):
  n=r.randrange(1,25);docs.append([(None if j==0 else r.randrange(j),'Name'+str(r.randrange(8))) for j in range(n)])
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-treelib-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import treelib,six,sys,importlib.metadata as md;assert all(p in m.__file__ for p,m in zip(sys.argv[1:],(treelib,six)));assert md.version('treelib')=='1.8.0' and six.__version__==md.version('six')=='1.17.0' and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  cases=[GOLDEN];group=HEADER;group_nodes=group_docs=0
  for k,doc in enumerate(docs):
   if group_docs and (group_docs>=4 or group_nodes+len(doc)>64):
    cases.append(group);group=HEADER;group_nodes=group_docs=0
   ctor=("R","T.Tree","treelib.Tree")[k%3];code=f"t={ctor}()\na=t\n";children=[[] for _ in doc]
   for i,(parent,tag) in enumerate(doc):
    par="" if parent is None and k%2 else ",parent=None" if parent is None else f",parent='N{parent}'"
    code+=f"n{i}={('t','a')[i%2]}.create_node({tag!r},'N{i}'{par})\nprint(n{i}.tag,n{i}.identifier,len(t))\n"
    if i==0:code+="old=t.children('N0')\n"
    if parent is not None:children[parent].append(i)
   code+="print(len(old),len(a))\n"
   for i,kids in enumerate(children):
    code+=f"p=a.children('N{i}')\nq=p\nprint(len(q))\n"
    for j,kid in enumerate(kids):
     idx=j if j%2 else j-len(kids)
     code+=f"print(p[{idx}].tag,q[{idx}].identifier,p[{idx}] is n{kid},q[{idx}] == n{kid})\n"
   group+=code;group_nodes+=len(doc);group_docs+=1
  if group_docs:cases.append(group)
  for code in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_treelib" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  e="t=R()\na=t.create_node('Root','R')\nb=t.create_node('Bee','B',parent='R')\n"
  errors=[e+s for s in ("t.create_node('Other','B',parent='R')\n","t.create_node('Other','B',parent='X')\n","t.create_node('Other','B')\n","t.create_node('Other','C')\n","t.create_node('Other','C',parent='X')\n","print(len(t.children('X')))\n","print(t.children('R')[1].tag)\n","print(t.children('R')[-2].tag)\n","print(t.children('B')[0].tag)\n")]
  errors+=["t=R()\nt.create_node('Child','C',parent='X')\n","t=R()\nprint(len(t.children('X')))\n"]
  for code in errors:
   src.write_text(HEADER+code)
   q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout
   msg=q.stderr.splitlines()[-1].removeprefix(b"treelib.exceptions.");assert msg.startswith((b"DuplicatedNodeIdError:",b"MultipleRootError:",b"NodeIDAbsentError:",b"IndexError:"))
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and msg in z.stderr
  src.write_text(HEADER+"t=R()\nt.create_node('Root','R')\n"+"".join(f"t.create_node('N{i}','N{i}',parent='R')\n" for i in range(64)))
  ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and b"treelib subset node limit exceeded" in z.stderr
  for s in REJECTS+["".join(f"t{i}=R()\n" for i in range(17)),"t=R()\n"+"t.create_node('Root','R')\n"*257]:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import treelib\n","import treelib as T\n","from treelib import Tree as R\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_treelib" not in got;inert+=1
 print(f"PASS {len(docs)} pinned trees + golden, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 11 reference errors + 1 native limit, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
