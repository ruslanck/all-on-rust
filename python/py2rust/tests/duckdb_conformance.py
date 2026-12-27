"""Pinned DuckDB single literal parameter projection, actual native parity; no SQL engine."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='39ffeb136abed770a496e5592a464f18a07b1543e7ddb1ff6453215e179f1647'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import duckdb as D\nfrom duckdb import connect as C\nfrom duckdb import connect\n'
FUNS=['D.connect', 'C', 'connect']
REJECTS=["print(C(':memory:').execute('SELECT ?',[True]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[None]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1.0]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[[1]]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',(1,)).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1+2]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[--1]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[+None]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1<<3]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[-9223372036854775809]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[9223372036854775808]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1,2]).fetchall())\n", "print(C(':memory:').execute('SELECT ?').fetchall())\n", "print(C(':memory:').execute('select ?',[1]).fetchall())\n", "print(C(':memory:').execute('SELECT  ?',[1]).fetchall())\n", "print(C(':memory:').execute(' SELECT ?',[1]).fetchall())\n", "print(C(':memory:').execute('SELECT ?;',[1]).fetchall())\n", "print(C(':memory:').execute('SELECT 1',[1]).fetchall())\n", "print(C(':memory:').execute('SELECT ?,?',[1]).fetchall())\n", "print(C(':memory:').execute('CREATE TABLE x(i INT)',[1]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1],foo=True).fetchall())\n", "print(C(':memory:').execute(query='SELECT ?',parameters=[1]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchall(1))\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchone())\n", "print(C(':memory:').execute('SELECT ?',[1]))\n", "print(C(':memory:'))\n", "print(C('MUST_NOT_EXIST').execute('SELECT ?',[1]).fetchall())\n", "print(C().execute('SELECT ?',[1]).fetchall())\n", "print(C(database=':memory:').execute('SELECT ?',[1]).fetchall())\n", "print(C(':memory:',read_only=True).execute('SELECT ?',[1]).fetchall())\n", "n=1\nprint(C(':memory:').execute('SELECT ?',[n]).fetchall())\n", "p=[1]\nprint(C(':memory:').execute('SELECT ?',p).fetchall())\n", "conn=C(':memory:')\nprint(conn.execute('SELECT ?',[1]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[open('MUST_NOT_EXIST','w').write('x')]).fetchall())\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchall()[:])\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchall()[False])\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchall()[0][:])\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchall()[0]==(1,))\n", "print(C(':memory:').execute('SELECT ?',[1]).fetchall()==C(':memory:').execute('SELECT ?',[1]).fetchall())\n", "rows=C(':memory:').execute('SELECT ?',[1]).fetchall()\nrows[0]=1\n", "rows=C(':memory:').execute('SELECT ?',[1]).fetchall()\nrows.append(2)\n", "row=C(':memory:').execute('SELECT ?',[1]).fetchall()[0]\nrow[0]=2\n", "print(D.sql('SELECT 1'))\n", 'from duckdb import connect as print\nprint(1)\n', 'from duckdb import *\nprint(1)\n', 'from duckdb import sql\nprint(1)\n', "D=1\nprint(D.connect(':memory:').execute('SELECT ?',[1]).fetchall())\n", "C=1\nprint(C(':memory:').execute('SELECT ?',[1]).fetchall())\n", "def f(C: int) -> int:\n return C(':memory:').execute('SELECT ?',[1]).fetchall()[0][0]\nprint(f(0))\n", "x: int=1\n__annotations__=1\nprint(C(':memory:').execute('SELECT ?',[1]).fetchall())\n", "__annotations__=C(':memory:').execute('SELECT ?',[1]).fetchall()\nprint(1)\n"]
L=-(1<<63);U=(1<<63)-1
def expr(v,i=0):return f'{FUNS[i%3]}(":memory:").execute("SELECT ?",[{v!r}]).fetchall()'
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
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1")
 refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1"}
 docs=[0,1,-1,L,U,L+1,U-1,-2147483648,2147483647,-2147483649,2147483648]
 r=random.Random(232);docs.extend(r.randrange(L,U+1) for _ in range(160))
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-duckdb-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import duckdb,sys,platform,importlib.metadata as m;assert sys.argv[1] in duckdb.__file__;assert m.version('duckdb')=='2.0.1';assert sys.version_info[:3]==(3,12,16) and platform.machine()=='x86_64' and platform.system()=='Linux'",ref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];code=HEADER
   for j,v in enumerate(batch):
    code+=f"rows={expr(v,i+j)}\nother=rows\nrow=other[-1]\nprint(rows,str(rows),len(rows),bool(rows))\nprint(row,str(row),len(row),bool(row),row[0],row[-1])\nfor r in rows:\n print(r)\n for x in r:\n  print(x)\n"
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_duckdb" in rust.read_bytes() and b"mod py_sqlite" not in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  errors=[f'print({expr(0)}[{i}])' for i in (1,-2,(1<<127)-1)]+[f'print({expr(0)}[0][{i}])' for i in (1,-2,(1<<127)-1)]
  for s in errors:
   src.write_text(HEADER+s+"\n");q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and b"IndexError:" in q.stderr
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
  for decl in ("import duckdb\n","import duckdb as D\n","from duckdb import connect\n","from duckdb import connect as C\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_duckdb" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} runtime IndexError refs, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
