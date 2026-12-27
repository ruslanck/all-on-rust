"""Pinned NetworkX Graph ordered adjacency subset, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('networkx-3.7-py3-none-any.whl', 'e3fd2c13a7814cee3746340d8d7f8598a67f16a58bf47fb7f8793fab6efca1b0')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import networkx as N\nimport networkx\nfrom networkx import Graph as G\n'
REJECTS=["g=G([('A','B')])\n", "g=G(name='A')\n", 'print(G())\n', "g=G()\ng.add_edge('A','B',weight=1)\n", "g=G()\ng.add_edge('A')\n", "g=G()\ng.add_edge('A','B','C')\n", "g=G()\ng.add_edge('A',1)\n", "g=G()\ng.add_edge('A',True)\n", "g=G()\ng.add_edge('A','')\n", "g=G()\ng.add_edge('A','é')\n", "g=G()\ng.add_edge('A','x y')\n", "g=G()\ng.add_edge('A','x-y')\n", "g=G()\ng.add_edge('A','xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx')\n", "g=G()\nv='B'\ng.add_edge('A',v)\n", "g=G()\ng.add_edge('A',open('MUST_NOT_EXIST','w').write('x'))\n", "g=G()\ng.add_node('A')\n", "g=G()\ng.remove_edge('A','B')\n", "g=G()\nx=g.add_edge('A','B')\n", "g=G()\nprint(g.add_edge('A','B'))\n", "g=G()\nif True:\n g.add_edge('A','B')\n", "g=G()\ng.add_edge('A','B')\nprint(g.neighbors('A'))\n", "g=G()\ng.add_edge('A','B')\nprint(list(g.neighbors('A',1)))\n", "g=G()\ng.add_edge('A','B')\nprint(list(g.neighbors(n='A')))\n", "g=G()\ng.add_edge('A','B')\nn='A'\nprint(list(g.neighbors(n)))\n", "g=G()\ng.add_edge('A','B')\nprint(list(g.neighbors(1)))\n", "g=G()\ng.add_edge('A','B')\nprint(g)\n", "g=G()\ng.add_edge('A','B')\nprint(bool(g))\n", "g=G()\ng.add_edge('A','B')\nprint(g==g)\n", "g=G()\ng.add_edge('A','B')\nprint(g is g)\n", "g=G()\ng.add_edge('A','B')\nprint(g['A'])\n", "g=G()\ng.add_edge('A','B')\nprint(g.degree)\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nv.append('C')\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nv[0]='C'\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nprint(v[64])\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nprint(v[True])\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\ni=0\nprint(v[i])\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nprint(v[0:1])\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nprint(bool(v))\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nprint(v==v)\n", "g=G()\ng.add_edge('A','B')\nv=list(g.neighbors('A'))\nprint(v is v)\n", "g=G()\ng.add_edge('A','B')\nlist=1\nprint(list(g.neighbors('A')))\n", 'import networkx as print\nprint(1)\n', 'from networkx import DiGraph\nprint(1)\n', 'from networkx import *\nprint(1)\n', '__annotations__=G()\nprint(1)\n', "g=G()\ng.add_edge('A','B')\n__annotations__=list(g.neighbors('A'))\nprint(1)\n", "g=G()\ng.add_edge('A','B')\nprint(list(g.neighbors('A'))+list(g.neighbors('A')))\n", "g=G()\ng.add_edge('A','B')\nprint(g.number_of_nodes())\n", "g=G()\ng.add_edge('A','B')\n__builtins__=1\nprint(len(g))\n"]
GOLDEN="import networkx as N\nimport networkx\nfrom networkx import Graph as G\ng=G()\na=g\nprint(len(g))\na.add_edge('A','C')\ng.add_edge('A','B')\na.add_edge('A','A')\ng.add_edge('C','A')\nbefore=list(a.neighbors('A'))\ng.add_edge('A','D')\nprint(before,list(g.neighbors('A')),list(a.neighbors('C')))\nprint(len(g),len(before),before[-1],list(g.neighbors('A'))[0])\nb=networkx.Graph()\nb.add_edge('X','X')\nprint(len(b),str(list(b.neighbors('X'))))\nc=N.Graph()\nprint(len(c))\n"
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
 p.add_argument("--networkx-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.networkx_reference_dir.resolve()
 for wheel,pin in PINS:verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 r=random.Random(243)
 docs=[ [('a','a')], [('a','c'),('a','b'),('c','a'),('a','a'),('a','c')], [('Hub','N'+str(i)) for i in range(63)]+[('Hub','Hub')]]
 for i in range(32):
  nodes=['N'+str(j) for j in range(r.randrange(2,33))]
  edges=[(r.choice(nodes),r.choice(nodes)) for j in range(r.randrange(1,33))]
  docs.append(edges)
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-networkx-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import networkx,sys,importlib.metadata as md;assert sys.argv[1] in networkx.__file__;assert networkx.__version__==md.version('networkx')=='3.7' and sys.version_info[:3]==(3,12,16)",ref],refenv))
  cases=[GOLDEN]
  for k in range(0,len(docs),4):
   code=HEADER
   for i,edges in enumerate(docs[k:k+4],k):
    ctor=("G","N.Graph","networkx.Graph")[i%3]
    code+=f"g={ctor}()\na=g\nprint(len(g))\n"
    add=lambda u,v,f:f"{f}.add_edge({u!r},{v!r})\n"
    u,v=edges[0];code+=add(u,v,'a')+f"before=list(g.neighbors({u!r}))\n"
    for j,(u1,v1) in enumerate(edges[1:]):code+=add(u1,v1,('a','g')[j%2])
    code+=f"print(before,len(before),before[-1],len(g))\n"
    for node in dict.fromkeys(n for e in edges for n in e):
     code+=f"n=list(a.neighbors({node!r}))\nprint(n,len(n),n[0],n[-1])\n"
   cases.append(code)
  for code in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_networkx" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  e="g=G()\ng.add_edge('a','b')\n"
  for expr in ("list(g.neighbors('missing'))","list(g.neighbors('a'))[1]","list(g.neighbors('a'))[-2]"):
   code=HEADER+e+"print("+expr+")\n";src.write_text(code)
   q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and (b"IndexError" in q.stderr or b"NetworkXError" in q.stderr)
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout;message=q.stderr.splitlines()[-1];message=message[message.index(b"NetworkXError:"):] if b"NetworkXError:" in message else message;assert message in z.stderr
  src.write_text(HEADER+"g=G()\n"+"".join(f"g.add_edge('Hub','N{i}')\n" for i in range(64)))
  ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and b"networkx subset graph bounds exceeded" in z.stderr
  for s in REJECTS+["".join(f"g{i}=G()\n" for i in range(17)),"g=G()\n"+"g.add_edge('A','A')\n"*257]:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import networkx\n","import networkx as N\n","from networkx import Graph as G\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_networkx" not in got;inert+=1
 print(f"PASS {len(docs)} pinned graphs and golden, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 3 reference errors + 1 native limit, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
