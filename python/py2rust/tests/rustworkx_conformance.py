"""Pinned rustworkx default append-only multigraph, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('rustworkx-0.18.1-cp310-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl', '1ebd2441a51c68a784df8c62dc2e6f1a9f58c0eb1c2e21fd59776e08f55c0c0b'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import rustworkx as R\nimport rustworkx\nfrom rustworkx import PyGraph as G\n'
REJECTS=['g=G(multigraph=False)\n', 'g=G(True)\n', 'print(G())\n', 'g=G()\ng.add_node()\n', "g=G()\ng.add_node('a',1)\n", 'g=G()\ng.add_node(1)\n', 'g=G()\ng.add_node(True)\n', "g=G()\ng.add_node('')\n", "g=G()\ng.add_node('é')\n", "g=G()\ng.add_node('x y')\n", "g=G()\ng.add_node('x-y')\n", "g=G()\ng.add_node('xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx')\n", "g=G()\nv='a'\ng.add_node(v)\n", "g=G()\ng.add_node(open('MUST_NOT_EXIST','w').write('x'))\n", 'g=G()\nprint(g.add_node(None))\n', 'g=G()\nif True:\n g.add_node(None)\n', "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a,b)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a,b,'w')\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a,b,1)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a,b,None,False)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a,b,None,weight=None)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(True,b,None)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a+1,b,None)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge('a',b,None)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ni='a'\ng.add_edge(i,b,None)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(1.0,b,None)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g.add_edge(a,b,None))\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.remove_node(a)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.remove_edge(a,b)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g.num_edges(0))\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g.num_nodes())\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g.nodes())\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(bool(g))\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(len(g))\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g==g)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g is g)\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng[a]=None\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\nprint(g[a])\n", 'import rustworkx as print\nprint(1)\n', 'from rustworkx import PyDiGraph\nprint(1)\n', 'from rustworkx import *\nprint(1)\n', '__annotations__=G()\nprint(1)\n', "g=G()\na=g.add_node('a')\nb=g.add_node(None)\n__builtins__=1\nprint(g.num_edges())\n", "g=G()\na=g.add_node('a')\nb=g.add_node(None)\ng.add_edge(a,b,False)\n"]
GOLDEN="import rustworkx as R\nimport rustworkx\nfrom rustworkx import PyGraph as G\ng=G()\na=g\nn=a.add_node('a')\nm=g.add_node(None)\nprint(n,m,g.num_edges())\ne=a.add_edge(n,m,None)\nf=g.add_edge(n,m,None)\nh=g.add_edge(m,n,None)\ni=a.add_edge(m,m,None)\nprint(e,f,h,i,g.num_edges(),a.num_edges())\na.add_node('B')\na.add_edge(2,2,None)\nprint(g.num_edges())\nb=R.PyGraph()\nb.add_node(None)\nj=b.add_edge(0,0,None)\nprint(j,b.num_edges(),g.num_edges())\nc=rustworkx.PyGraph()\nprint(c.num_edges())\n"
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
 names=("rustworkx","numpy")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 r=random.Random(245)
 docs=[(1,[(0,0)]*4),(2,[(0,1),(1,0),(0,1),(0,0),(1,1)]),(64,[(i%64,(i//64)%64) for i in range(256)])]
 for i in range(32):
  n=r.randrange(1,65);docs.append((n,[(r.randrange(n),r.randrange(n)) for j in range(r.randrange(0,65))]))
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-rustworkx-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import rustworkx,numpy,sys,importlib.metadata as md;assert all(p in m.__file__ for p,m in zip(sys.argv[1:],(rustworkx,numpy)));assert rustworkx.__version__==md.version('rustworkx')=='0.18.1' and numpy.__version__=='2.5.5' and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  cases=[GOLDEN];group=HEADER;group_ops=group_docs=0
  for k,(n,edges) in enumerate(docs):
   if group_docs and (group_docs>=4 or group_ops+n+len(edges)>320):
    cases.append(group);group=HEADER;group_ops=group_docs=0
   ctor=("G","R.PyGraph","rustworkx.PyGraph")[k%3]
   code=f"g={ctor}()\na=g\nprint(g.num_edges())\n"
   for i in range(n):
    payload='None' if i%2 else repr('N'+str(i))
    code+=f"v{i}={('g','a')[i%2]}.add_node({payload})\nprint(v{i},g.num_edges())\n"
   for j,(u,v) in enumerate(edges):
    a1=str(u) if j%2 else f'v{u}'
    b1=str(v) if j%3 else f'v{v}'
    code+=f"e={('g','a')[j%2]}.add_edge({a1},{b1},None)\nprint(e,a.num_edges())\n"
   group+=code;group_ops+=n+len(edges);group_docs+=1
  if group_docs:cases.append(group)
  for code in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_rustworkx" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  e="g=G()\na=g.add_node(None)\n"
  for a1,b1 in (("1","0"),("0","1"),("-1","0"),("0","-1"),("18446744073709551616","0"),("0","18446744073709551616"),("1","-1"),("18446744073709551615","0"),("-170141183460469231731687303715884105728","0")):
   code=HEADER+e+f"g.add_edge({a1},{b1},None)\n";src.write_text(code)
   q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and (b"IndexError" in q.stderr or b"OverflowError" in q.stderr)
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout;message=next(line for line in q.stderr.splitlines() if line.startswith((b"IndexError:",b"OverflowError:")));assert message in z.stderr
  for code,err in ((HEADER+"g=G()\n"+"g.add_node(None)\n"*65,b"subset node limit exceeded"),(HEADER+e+"g.add_edge(0,0,None)\n"*257,b"subset edge limit exceeded")):
   src.write_text(code);ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and err in z.stderr
  for s in REJECTS+["".join(f"g{i}=G()\n" for i in range(17)),"g=G()\n"+"g.add_node(None)\n"*513]:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import rustworkx\n","import rustworkx as R\n","from rustworkx import PyGraph as G\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_rustworkx" not in got;inert+=1
 print(f"PASS {len(docs)} pinned multigraphs + golden, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 9 reference errors + 2 native limits, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
