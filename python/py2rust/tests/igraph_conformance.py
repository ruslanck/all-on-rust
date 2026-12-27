"""Pinned igraph undirected cycle degree projection, native parity."""
import argparse,hashlib,os,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('igraph-1.0.0-cp39-abi3-manylinux_2_28_x86_64.whl', '2d04c2c76f686fb1f554ee35dfd3085f5e73b7965ba6b4cf06d53e66b1955522'), ('texttable-1.7.6-py2.py3-none-any.whl', '34ffb8aa73dc6b1f4a2fc277b3352a82c5f73b7e37e1e3b88d484c01afbd52ea')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import igraph as I\nimport igraph\nfrom igraph import Graph as G\n'
REJECTS=['print(G.Ring(0).degree())\n', 'print(G.Ring(1).degree())\n', 'print(G.Ring(2).degree())\n', 'print(G.Ring(257).degree())\n', 'print(G.Ring(True).degree())\n', 'print(G.Ring(3.0).degree())\n', 'print(G.Ring(-3).degree())\n', 'print(G.Ring(+3).degree())\n', 'n=4\nprint(G.Ring(n).degree())\n', 'print(G.Ring().degree())\n', 'print(G.Ring(n=4).degree())\n', 'print(G.Ring(4,directed=False).degree())\n', 'print(G.Ring(4,directed=True).degree())\n', 'print(G.Ring(4,circular=False).degree())\n', 'print(G.Ring(4,False).degree())\n', 'print(G.Ring(4,mutual=True).degree())\n', 'print(G.Ring(4).degree(0))\n', 'print(G.Ring(4).degree(vertices=[0]))\n', "print(G.Ring(4).degree(mode='all'))\n", 'print(G.Ring(4).degree(loops=True))\n', 'g=G.Ring(4)\nprint(g.degree())\n', 'g=G()\nprint(g.degree())\n', 'print(G.Ring(4).vcount())\n', 'print(G.Ring(4).ecount())\n', 'print(G.Ring(4).is_directed())\n', 'print(G.Full(4).degree())\n', 'print(G.Ring(4))\n', "print(G.Ring(open('MUST_NOT_EXIST','w').write('x')).degree())\n", 'from igraph import Graph as len\nprint(1)\n', 'from igraph import GraphBase\nprint(1)\n', 'from igraph import *\nprint(1)\n', '__builtins__=1\nprint(G.Ring(4).degree())\n', 'x=G.Ring(4).degree()\nx.append(2)\n', 'print(G.Ring(4).degree(mode=1))\n', 'print(G.Ring(4, circular=True).degree())\n']
GOLDEN='import igraph as I\nimport igraph\nfrom igraph import Graph as G\na=G.Ring(3).degree()\nb=I.Graph.Ring(4).degree()\nc=igraph.Graph.Ring(8).degree()\nprint(a,b,len(c),c[-1],bool(c))\nd=c\nprint(str(d),len(G.Ring(256).degree()),G.Ring(3).degree()[0])\nfor i in range(len(a)):\n print(a[i])\n'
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
 names=("igraph","texttable")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-igraph-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import igraph,texttable,sys,importlib.metadata as md;assert all(p in m.__file__ for p,m in zip(sys.argv[1:],(igraph,texttable)));assert igraph.__version__==md.version('igraph')=='1.0.0' and md.version('texttable')=='1.7.6' and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  cases=[GOLDEN]
  for k in range(3,257,32):
   code=HEADER
   for n in range(k,min(k+32,257)):
    c=("G","I.Graph","igraph.Graph")[n%3]
    code+=f"x={c}.Ring({n}).degree()\ny=x\nprint(y,len(x),x[0],y[-1],bool(x))\n"
   cases.append(code)
  for code in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_igraph" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  for idx in ("3","-4"):
   code=HEADER+"print(G.Ring(3).degree()["+idx+"])\n";src.write_text(code)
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
  for decl in ("import igraph\n","import igraph as I\n","from igraph import Graph as G\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_igraph" not in got;inert+=1
 print(f"PASS all 254 ring sizes + golden, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 2 native index errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
