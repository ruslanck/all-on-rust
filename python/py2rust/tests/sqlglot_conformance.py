"""Pinned SQLGlot default dialect: bounded SELECT serialization, actual Rust parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='fe974bf4560d68a748c2defe14eba2873af6308a16fb43aa482d7539d86ae502'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import sqlglot as Q\nfrom sqlglot import parse_one as P\nfrom sqlglot import parse_one\n'
FUNS=['Q.parse_one', 'P', 'parse_one']
REJECTS=["print(Q.parse_one('').sql())\n", "print(Q.parse_one(' ').sql())\n", "print(Q.parse_one(';').sql())\n", "print(Q.parse_one('SELECT').sql())\n", "print(Q.parse_one('SELECT a').sql())\n", "print(Q.parse_one('SELECT a FROM').sql())\n", "print(Q.parse_one('SELECT a FROM t; SELECT b FROM u').sql())\n", "print(Q.parse_one('SELECT a FROM t;;').sql())\n", "print(Q.parse_one('SELECT a FROM t x').sql())\n", "print(Q.parse_one('SELECT a AS x FROM t').sql())\n", "print(Q.parse_one('SELECT a,b FROM t').sql())\n", "print(Q.parse_one('SELECT * FROM t').sql())\n", "print(Q.parse_one('SELECT 1 FROM t').sql())\n", "print(Q.parse_one('SELECT a FROM t WHERE x=1').sql())\n", "print(Q.parse_one('SELECT a FROM schema.t').sql())\n", 'print(Q.parse_one(\'SELECT "a" FROM t\').sql())\n', 'print(Q.parse_one(\'SELECT a FROM "t"\').sql())\n', "print(Q.parse_one('SELECT a FROM t --comment').sql())\n", "print(Q.parse_one('SELECT /*comment*/a FROM t').sql())\n", "print(Q.parse_one('SELECT a FROM t LIMIT 1').sql())\n", "print(Q.parse_one('WITH x AS (SELECT a FROM t) SELECT a FROM x').sql())\n", "print(Q.parse_one('DELETE FROM t').sql())\n", "print(Q.parse_one('SELECT xFROM t').sql())\n", "print(Q.parse_one('SELECTa FROM t').sql())\n", "print(Q.parse_one('SELECT a FROMt').sql())\n", "print(Q.parse_one('SELECT col_ FROM t').sql())\n", "print(Q.parse_one('SELECT a FROM tbl_').sql())\n", "print(Q.parse_one('SELECT col_zzzzzzzzzzzzzzzzzzzzzzzzzzzzz FROM t').sql())\n", "print(Q.parse_one('SELECT a FROM tbl_11111111111111111111111111111').sql())\n", "print(Q.parse_one('SELECT true FROM t').sql())\n", "print(Q.parse_one('SELECT null FROM t').sql())\n", "print(Q.parse_one('SELECT a FROM select').sql())\n", "print(Q.parse_one('SELECT _a FROM t').sql())\n", "print(Q.parse_one('SELECT test FROM t').sql())\n", "print(Q.parse_one('SELECT a FROM test').sql())\n", "print(Q.parse_one('SELECT col_a FROM col_b').sql())\n", "print(Q.parse_one('SELECT tbl_a FROM tbl_b').sql())\n", "print(Q.parse_one('SELECT й FROM t').sql())\n", "print(Q.parse_one('SELECT a\\xa0FROM t').sql())\n", "print(Q.parse_one('SELECT a\\x0bFROM t').sql())\n", "print(Q.parse_one('                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  SELECT a FROM t').sql())\n", "print(P(b'SELECT a FROM t').sql())\n", 'print(P().sql())\n', "print(P('SELECT a FROM t','mysql').sql())\n", "print(P('SELECT a FROM t',read='mysql').sql())\n", "print(P('SELECT a FROM t',dialect='mysql').sql())\n", "print(P('SELECT a FROM t').sql(dialect='mysql'))\n", "print(P('SELECT a FROM t').sql(pretty=True))\n", "print(P('SELECT a FROM t').sql('mysql'))\n", "print(P('SELECT a FROM t').dump())\n", "print(P('SELECT a FROM t'))\n", "print(P('SELECT a FROM t').args)\n", "s='SELECT a FROM t'\nprint(P(s).sql())\n", "print(P(open('MUST_NOT_EXIST','w').write('SELECT a FROM t')).sql())\n", "print(Q.transpile('SELECT a FROM t'))\n", "p=P('SELECT a FROM t')\nprint(p.sql())\n", 'from sqlglot import parse_one as print\nprint(1)\n', 'from sqlglot import *\nprint(1)\n', 'from sqlglot import transpile\nprint(1)\n', "P=1\nprint(P('SELECT a FROM t').sql())\n", "Q=1\nprint(Q.parse_one('SELECT a FROM t').sql())\n", "def f(P: str) -> str:\n return P('SELECT a FROM t').sql()\nprint(f('x'))\n", "x: int=1\n__annotations__=1\nprint(P('SELECT a FROM t').sql())\n"]
def expr(s,i):return f'{FUNS[i%len(FUNS)]}({s!r}).sql()'
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args();wheel=a.reference.resolve()
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 docs=["SELECT a FROM t"," "*497+"SELECT a FROM t","SELECT col_"+("A"*28)+" FROM tbl_"+("0"*28)+";","SELECT col__ FROM tbl__","SELECT COL_0 FROM TBL_0"]
 r=random.Random(225);ws=['',' ','\t','\n','\r',' \t\r\n']; alphabet='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_'
 cs=list('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ')+['id','name','age','price','ID','NAME','AGE','PRICE']
 ts=list('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ')+['users','customers','orders','items','USERS','CUSTOMERS','ORDERS','ITEMS']
 for i in range(240):
  c=r.choice(cs) if i%2 else r.choice(('col_','COL_','CoL_'))+''.join(r.choices(alphabet,k=r.randrange(1,29)))
  t=r.choice(ts) if i%3 else r.choice(('tbl_','TBL_','TbL_'))+''.join(r.choices(alphabet,k=r.randrange(1,29)))
  k=''.join(x.upper() if r.randrange(2) else x.lower() for x in 'select')
  f=''.join(x.upper() if r.randrange(2) else x.lower() for x in 'from')
  docs.append(r.choice(ws)+k+r.choice(ws[1:])+c+r.choice(ws[1:])+f+r.choice(ws[1:])+t+r.choice(ws)+(';' if r.randrange(2) else '')+r.choice(ws))
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-sqlglot-") as tmp:
  d=Path(tmp);ref=d/"ref";src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  with zipfile.ZipFile(wheel) as z:
   assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist());z.extractall(ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import sqlglot,sys,importlib.metadata as m;assert sys.argv[1] in sqlglot.__file__ and m.version('sqlglot')=='30.41.0'",ref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];src.write_text(HEADER+''.join(f'print({expr(s,i+j)})\n' for j,s in enumerate(batch)),encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_sqlglot" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],env|{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  for s in ("SELECT a FROM","SELECT a FROM (","SELECT a FROM t WHERE"):
   src.write_text(HEADER+f'print({expr(s,0)})\n');q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and not q.stdout and b"ParseError" in q.stderr;failures+=1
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
  for decl in ("import sqlglot\n","import sqlglot as Q\n","from sqlglot import parse_one\n","from sqlglot import parse_one as P\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_sqlglot" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} safe actual ParseError references, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
