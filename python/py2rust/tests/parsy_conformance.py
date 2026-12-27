"""Pinned parsy literal full parser reference / actual Rust parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN="5e981613d9d2d8b68012d1dd0afe928967bea2e4eefdb76c2f545af0dd02a9e7"
ROOT=Path(__file__).resolve().parents[1]
HEADER="from parsy import string as S\nimport parsy as P\n"
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args();wheel=a.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 docs=["","abc","a"*256,"😀"*64,"e\u0301","é","\ud7ff","\ue000","\U0010ffff","\uffff"]+[chr(i) for i in range(256)]+[chr(i) for i in (0x100,0x400,0x10000,0x2028,0x2029)]
 r=random.Random(222);alphabet='a b\x00\n\r\t\\"éПривет汉😀';docs += ["".join(r.choices(alphabet,k=r.randrange(1,65))) for _ in range(180)]
 rejects=["print(S('a').parse('ab'))\n", "print(S('a').parse(''))\n", "print(S('a').parse('b'))\n", "print(S('a').parse_partial('a'))\n", "print(S('a'))\n", "print(S('a').parse('a', extra=True))\n", "print(S('a', extra=True).parse('a'))\n", "print(S('a').parse(text='a'))\n", "print(S('a').parse())\n", "print(S('a').parse(1))\n", "print(S(1).parse('a'))\n", "print(S('\\ud800').parse('\\ud800'))\n", "print(S('xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx').parse('xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'))\n", "print(S('😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀').parse('😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀😀'))\n", "x='a'\nprint(S(x).parse('a'))\n", "x='a'\nprint(S('a').parse(x))\n", "print(S(open('MUST_NOT_EXIST','w').write('a')).parse('a'))\n", "from parsy import string as print\nprint('a')\n", 'from parsy import *\nprint(1)\n', "s=S\nprint(s('a').parse('a'))\n", "P=1\nprint(P.string('a').parse('a'))\n", "S=1\nprint(S('a').parse('a'))\n", "x: int=1\n__annotations__=1\nprint(S('a').parse('a'))\n"];total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-parsy-") as tmp:
  d=Path(tmp);ref=d/"ref";src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  with zipfile.ZipFile(wheel) as z:
   assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist());z.extractall(ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import parsy,sys,importlib.metadata as m;assert sys.argv[1] in parsy.__file__ and m.version('parsy')=='2.2'",ref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];src.write_text(HEADER+"".join(f"print({'S' if j%2 else 'P.string'}({x!r}).parse({x!r}))\n" for j,x in enumerate(batch)),encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_parsy" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],env|{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  for x,y in [("a",""),("","a"),("a","ab"),("ab","a"),("é","e\u0301")]:
   src.write_text(HEADER+f"print(S({x!r}).parse({y!r}))\n");q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and b"ParseError" in q.stderr and not q.stdout;failures+=1
  for s in rejects:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import parsy\n","import parsy as P\n","from parsy import string\n","from parsy import string as S\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_parsy" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} actual safe ParseError references, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
