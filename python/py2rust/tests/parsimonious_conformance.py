"""Actual pinned parsimonious literal ordered-choice PEG projection parity."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS={'parsimonious-0.11.0-py3-none-any.whl':'32e3818abf9f05b3b9f3b6d87d128645e30177e91f614d2277d88a0aea98fae2','regex-2026.1.15-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl':'c32bef3e7aeee75746748643667668ef941d28b003bfc89994ecf09a10f7a1b5'}
ROOT=Path(__file__).resolve().parents[1]
HEADER='from parsimonious.grammar import Grammar\nfrom parsimonious.grammar import Grammar as G\nfrom parsimonious import Grammar as H\nimport parsimonious\nimport parsimonious as P\n'
def plain(c):return c not in '"\\' and (32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff)
def grammar(a,b):return 'start = "'+a+'" / "'+b+'"'
def cases():
 vals=[' ','  a  b  ','a','ab','ba','Привет & < > 😀','文言文','Café\xa0Ö','\u2028\u2029','\U0010ffff','\ue000','\ufffd','\U00010000','\ud7ff','&'*64,'😀'*64,' '*64,"'quoted'","# / = ( )","[x] -> 123", 'https://example.invalid','<text:p>','<!DOCTYPE x>','\ufeff','\u200b']
 vals+=[chr(i) for i in range(32,127) if plain(chr(i))]
 vals+=['a'*n for n in range(1,65)]
 r=random.Random(2212026)
 for i in range(160):
  v=''.join(chr(k) for k in (r.choice([0x20,0x26,0x3c,0x3e,0x27,0x401,0x4e2d,0x1f600,0x2028,r.randrange(0x20,0x110000)]) for _ in range(r.randrange(1,65))) if plain(chr(k)))
  if v:vals.append(v)
 for i,v in enumerate(vals):
  other=vals[(i+7)%len(vals)]
  # Test both alternatives in opposite order where the earlier prefix
  # does not shadow a complete later alternative.
  yield grammar(v,other),v
  if not v.startswith(other) or other==v:yield grammar(other,v),v
 for a,b in [('ab','a'),('😀x','😀'),('a','ab'),('same','same'),('abc','xyz'),('a'*64,'a'),('a','a'*64),('😀'*64,'🚀'*64)]:
  yield grammar(a,b),a
  if not b.startswith(a) or a==b:yield grammar(a,b),b
def expr(g,x,i=0,mode='text'):
 c=['Grammar','G','H','parsimonious.Grammar','P.Grammar'][i%5]
 return f'{c}({g!r}).parse({x!r}).{mode}'
def safe_failures():
 # Actual reference on known-safe grammar and synthetic input only.
 return [(grammar('a','ab'),'ab','IncompleteParseError'),(grammar('ab','a'),'abc','IncompleteParseError'),(grammar('x','y'),'z','ParseError'),(grammar('😀','😀x'),'😀x','IncompleteParseError'),(grammar('a','b'),'','ParseError'),(grammar('a'*64,'b'),'a'*65,'IncompleteParseError')]
def rejects():
 g=grammar('a','ab');s=expr(g,'a')
 bad=['start = "a" / "ab"\n',' start = "a" / "ab"','start="a"/"ab"','start = "a"  / "ab"','start = "a" / "ab" / "abc"','other = "a" / "ab"','start = "a" / "ab"\nother = "x"','start = ~"a" / "ab"','start = "a"+ / "ab"','start = "a" / name','start = "a" / "b" #comment','start = "" / "b"','start = "a" / ""',grammar('a'*65,'b'),grammar('😀'*65,'b'),grammar('a\n','b'),grammar('a\r','b'),grammar('a\t','b'),grammar('a\x00','b'),grammar('a\x7f','b'),grammar('a\x85','b'),grammar('a\ud800','b'),grammar('a\ufffe','b'),grammar('a\uffff','b'),grammar('a"','b'),grammar('a\\','b'),'start = __import__("os") / "b"']
 for x in bad:yield 'print('+expr(x,'a')+')\n'
 for fail_g,fail_x,e in safe_failures():yield 'print('+expr(fail_g,fail_x)+')\n'
 for x in ['a'*257,'😀'*257,'a\n','a\x00','a\ud800','a"','a\\']:yield 'print('+expr(g,x)+')\n'
 for a,b in [('Grammar('+repr(g)+')','Grammar(grammar)'),('Grammar('+repr(g)+')','Grammar(1)'),('Grammar('+repr(g)+')','Grammar(b"abc")'),('Grammar('+repr(g)+')','Grammar('+repr(g)+', default_rule="start")'),('Grammar('+repr(g)+')','Grammar(rules='+repr(g)+')'),(".parse('a')",".parse(source)"),(".parse('a')",".parse(b'a')"),(".parse('a')",".parse('a', pos=0)"),(".parse('a')",".parse(text='a')"),(".parse('a')",".match('a')"),(".parse('a')",".parse()"),('.text','.children'),('.text','.expr'),('.text','.expr_name'),('.text','')]:
  assert a in s;yield 'print('+s.replace(a,b,1)+')\n'
 yield from ('print(Grammar('+repr(g)+'))\n','print(Grammar)\n','Grammar=1\nprint('+s+')\n','from parsimonious.grammar import Grammar as str\nprint('+s+')\n','from parsimonious.grammar import *\nprint('+s+')\n','from parsimonious.grammar import TokenGrammar\nprint('+s+')\n','import parsimonious.grammar\nprint('+s+')\n','x: int=1\n__annotations__=1\nprint('+s+')\n')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 refs=[args.reference.resolve()/n for n in PINS]
 for p in refs:assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-parsimonious-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native';deps=folder/'reference'
  for ref in refs:
   with zipfile.ZipFile(ref) as z:
    assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist());z.extractall(deps)
  refenv=env|{'PYTHONPATH':str(deps)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  require(run([sys.executable,'-S','-c',"import parsimonious,regex,sys,importlib.metadata as m; assert [m.version(x) for x in ('parsimonious','regex')]==['0.11.0','2026.1.15']; assert all(sys.argv[1] in x.__file__ for x in (parsimonious,regex))",deps],refenv))
  src.write_text('from parsimonious.grammar import Grammar\nfor g,x in '+repr([(g,x) for g,x,e in safe_failures()])+':\n    try: Grammar(g).parse(x)\n    except Exception as e: print(type(e).__name__)\n')
  observed=run([sys.executable,'-S',src],refenv);require(observed);assert observed.stdout==''.join(e+'\n' for g,x,e in safe_failures()).encode()
  for start in range(0,len(docs),24):
   batch=docs[start:start+24];source=HEADER;expected=[]
   for i,(g,x) in enumerate(batch):
    for mode,value in [('text',x),('start',0),('end',len(x))]:
     source+=f'print({expr(g,x,start+i,mode)})\n';expected.append(str(value))
   src.write_text(source,encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   assert want.stdout==''.join(v+'\n' for v in expected).encode('utf-8'),(start,want.stdout)
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_parsimonious' in rust.read_bytes();src.unlink()
   for flags in ([],['-O']):
    require(run([rustc,'--edition=2021',*flags,rust,'-o',exe]));got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout
    sha.update(got.stdout);total+=len(got.stdout);runs+=1
  for stmt in rejects():
   src.write_text(HEADER+stmt)
   for mode in ('stdout','absent','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'UNCHANGED')
    got=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])]);assert got.returncode and not got.stdout and b'Traceback' not in got.stderr and b'input.py:' in got.stderr,(stmt[:200],mode,got.stdout[-800:],got.stderr)
    if mode=='existing':assert rust.read_bytes()==b'UNCHANGED'
    else:assert not rust.exists()
    atomics+=1
  src.write_text('print(1)\n');plain_ref=run([sys.executable,converter,src]);require(plain_ref)
  for decl in HEADER.splitlines():
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain_ref.stdout and b'mod py_parsimonious' not in got.stdout
 print(f'PASS parsimonious: {len(docs)} synthetic PEG parses, {len(safe_failures())} actual safe reference no-match/incomplete, {runs} actual binaries, {total} stdout bytes SHA {sha.hexdigest()}, {atomics} atomic rejects, 5 inert imports')
if __name__=='__main__':main()
