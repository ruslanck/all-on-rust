"""Pinned pycparser one int declaration / actual native name parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e'
ROOT=Path(__file__).resolve().parents[1]
HEADER='from pycparser import c_parser as C\nfrom pycparser.c_parser import CParser as P\nfrom pycparser import CParser\nimport pycparser as M\n'
CTORS=['C.CParser', 'P', 'CParser', 'M.CParser', 'M.c_parser.CParser']
KEYWORDS=['int', 'auto', 'break', 'case', 'char', 'const', 'continue', 'default', 'do', 'double', 'else', 'enum', 'extern', 'float', 'for', 'goto', 'if', 'long', 'register', 'return', 'short', 'signed', 'sizeof', 'static', 'struct', 'switch', 'typedef', 'union', 'unsigned', 'void', 'volatile', 'while', 'inline', 'restrict', 'asm', 'alignas', 'alignof', 'bool', 'constexpr', 'false', 'nullptr', 'static_assert', 'thread_local', 'true', 'typeof', 'typeof_unqual']
REJECTS=["print(C.CParser().parse('').ext[0].name)\n", "print(C.CParser().parse('int;').ext[0].name)\n", "print(C.CParser().parse('intx;').ext[0].name)\n", "print(C.CParser().parse('int x').ext[0].name)\n", "print(C.CParser().parse('int 1;').ext[0].name)\n", "print(C.CParser().parse('int _x;').ext[0].name)\n", "print(C.CParser().parse('int X;').ext[0].name)\n", "print(C.CParser().parse('int a b;').ext[0].name)\n", "print(C.CParser().parse('int int;').ext[0].name)\n", "print(C.CParser().parse('int return;').ext[0].name)\n", "print(C.CParser().parse('int char;').ext[0].name)\n", "print(C.CParser().parse('int x=1;').ext[0].name)\n", "print(C.CParser().parse('int *x;').ext[0].name)\n", "print(C.CParser().parse('int x[1];').ext[0].name)\n", "print(C.CParser().parse('int x,y;').ext[0].name)\n", "print(C.CParser().parse('int x; int y;').ext[0].name)\n", "print(C.CParser().parse('int x(){}').ext[0].name)\n", "print(C.CParser().parse('int x; // comment').ext[0].name)\n", "print(C.CParser().parse('int /*c*/ x;').ext[0].name)\n", "print(C.CParser().parse('#include <x>\\nint x;').ext[0].name)\n", "print(C.CParser().parse('int\\tя;').ext[0].name)\n", "print(C.CParser().parse('int\\rx;').ext[0].name)\n", "print(C.CParser().parse('int aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa;').ext[0].name)\n", "print(C.CParser().parse('                                                                                                                                                                                                                                                           int x;').ext[0].name)\n", "print(C.CParser(1).parse('int x;').ext[0].name)\n", "print(P().parse('int x;', filename='foo').ext[0].name)\n", "print(P().parse(text='int x;').ext[0].name)\n", "print(P().parse('int x;').ext[1].name)\n", "print(P().parse('int x;').ext[-1].name)\n", "print(P().parse('int x;').ext[False].name)\n", "print(P().parse('int x;').ext[0].type)\n", 'print(P())\n', "print(P().parse('int x;'))\n", "s='int x;'\nprint(P().parse(s).ext[0].name)\n", "print(P().parse(open('MUST_NOT_EXIST','w').write('a')).ext[0].name)\n", "print(P().parse('int int;').ext[0].name)\n", "print(P().parse('int auto;').ext[0].name)\n", "print(P().parse('int break;').ext[0].name)\n", "print(P().parse('int case;').ext[0].name)\n", "print(P().parse('int char;').ext[0].name)\n", "print(P().parse('int const;').ext[0].name)\n", "print(P().parse('int continue;').ext[0].name)\n", "print(P().parse('int default;').ext[0].name)\n", "print(P().parse('int do;').ext[0].name)\n", "print(P().parse('int double;').ext[0].name)\n", "print(P().parse('int else;').ext[0].name)\n", "print(P().parse('int enum;').ext[0].name)\n", "print(P().parse('int extern;').ext[0].name)\n", "print(P().parse('int float;').ext[0].name)\n", "print(P().parse('int for;').ext[0].name)\n", "print(P().parse('int goto;').ext[0].name)\n", "print(P().parse('int if;').ext[0].name)\n", "print(P().parse('int long;').ext[0].name)\n", "print(P().parse('int register;').ext[0].name)\n", "print(P().parse('int return;').ext[0].name)\n", "print(P().parse('int short;').ext[0].name)\n", "print(P().parse('int signed;').ext[0].name)\n", "print(P().parse('int sizeof;').ext[0].name)\n", "print(P().parse('int static;').ext[0].name)\n", "print(P().parse('int struct;').ext[0].name)\n", "print(P().parse('int switch;').ext[0].name)\n", "print(P().parse('int typedef;').ext[0].name)\n", "print(P().parse('int union;').ext[0].name)\n", "print(P().parse('int unsigned;').ext[0].name)\n", "print(P().parse('int void;').ext[0].name)\n", "print(P().parse('int volatile;').ext[0].name)\n", "print(P().parse('int while;').ext[0].name)\n", "print(P().parse('int inline;').ext[0].name)\n", "print(P().parse('int restrict;').ext[0].name)\n", "print(P().parse('int asm;').ext[0].name)\n", "print(P().parse('int alignas;').ext[0].name)\n", "print(P().parse('int alignof;').ext[0].name)\n", "print(P().parse('int bool;').ext[0].name)\n", "print(P().parse('int constexpr;').ext[0].name)\n", "print(P().parse('int false;').ext[0].name)\n", "print(P().parse('int nullptr;').ext[0].name)\n", "print(P().parse('int static_assert;').ext[0].name)\n", "print(P().parse('int thread_local;').ext[0].name)\n", "print(P().parse('int true;').ext[0].name)\n", "print(P().parse('int typeof;').ext[0].name)\n", "print(P().parse('int typeof_unqual;').ext[0].name)\n", 'from pycparser import CParser as print\nprint(1)\n', 'from pycparser import *\nprint(1)\n', 'from pycparser import parse_file\nprint(1)\n', "P=1\nprint(P().parse('int x;').ext[0].name)\n", "C=1\nprint(C.CParser().parse('int x;').ext[0].name)\n", "def f(P: str) -> str:\n return P().parse('int x;').ext[0].name\nprint(f('x'))\n", "x: int=1\n__annotations__=1\nprint(P().parse('int x;').ext[0].name)\n"]
def expr(s,i):return f'{CTORS[i%len(CTORS)]}().parse({s!r}).ext[0].name'
def main():
 p=argparse.ArgumentParser();p.add_argument("--reference",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args();wheel=a.reference.resolve()
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 docs=["int x;","int x_2;"," "*250+"int x;","int "+("a"*64)+";"]
 names=['x','a_2','number','abc123','intx','return_value','z'*64]+[chr(n) for n in range(97,123)]
 r=random.Random(223);alphabet='abcdefghijklmnopqrstuvwxyz0123456789_'
 names += [r.choice(alphabet[:26])+''.join(r.choices(alphabet,k=r.randrange(0,64))) for _ in range(300)]
 ws=['',' ','\t','\n',' \t\n']; sep=ws[1:]
 for n in names:
  if n not in KEYWORDS:docs.append(r.choice(ws)+'int'+r.choice(sep)+n+r.choice(ws)+';'+r.choice(ws))
 total=bins=atomics=inert=failures=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-pycparser-") as tmp:
  d=Path(tmp);ref=d/"ref";src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  with zipfile.ZipFile(wheel) as z:
   assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist());z.extractall(ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import pycparser,sys,importlib.metadata as m;assert sys.argv[1] in pycparser.__file__ and m.version('pycparser')=='3.12'",ref],refenv))
  for i in range(0,len(docs),24):
   batch=docs[i:i+24];src.write_text(HEADER+''.join(f'print({expr(s,i+j)})\n' for j,s in enumerate(batch)),encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));assert b"mod py_pycparser" in rust.read_bytes();src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],env|{"PATH":""}));assert out.stdout==expected and not out.stderr;digest.update(out.stdout);total+=len(out.stdout);bins+=1
  for s in ('int x','int 1;','int return;','int x y;','int x = ;'):
   src.write_text(HEADER+f'print({expr(s,0)})\n');q=run([sys.executable,"-S",src],refenv);assert q.returncode!=0 and b'ParseError' in q.stderr and not q.stdout;failures+=1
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
  for decl in ("import pycparser\n","import pycparser as M\n","from pycparser import c_parser\n","from pycparser import CParser\n","from pycparser.c_parser import CParser as P\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_pycparser" not in got;inert+=1
 print(f"PASS {len(docs)} pinned docs/{bins} actual debug+opt binaries/{total} exact stdout bytes SHA{digest.hexdigest()}, {failures} actual safe ParseError references, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
