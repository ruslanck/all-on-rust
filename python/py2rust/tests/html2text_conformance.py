"""Pinned html2text bounded single paragraph/local label reference parity."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='00569167ffdab3d7767a4cdf589b7f57e777a5ed28d12907d8c58769ec734acc'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import html2text\nimport html2text as M\nfrom html2text import html2text as H\n'
ALPHABET=''.join(chr(i) for i in [*range(32,127),*range(0xa0,0x100),*range(0x400,0x500)] if chr(i) not in '<>&/\\:@[]`|')
def make(label,link=False,ident='id'):
 return '<p>'+('<a href="#'+ident+'">'+label+'</a>' if link else label)+'</p>'
def expr(source,width=78,ctor='H'):
 return f'{ctor}({source!r}'+(',bodywidth=0' if width==0 else '')+')'
def cases():
 values=['',' ','  Hello   world  ','\xa0',' \xa0  ','a\xa0b','  a\xa0 ',' 12. item ','1. ','0. a','000. b','+ item','+ ','+x ','- item','-x ','- ','--x ','--- ',' - ','* x ','*hello ','**foo** ','# Heading ','foo*bar','a_b','Café Я','². item','½. item','a \xad b','x-y',' 1234. x ', 'a 1. b','a -- b','a'*64,'a '*32,' '*64]
 for label in values:yield make(label),78;yield make(label,True),0
 for c in ALPHABET:
  yield make(c),78;yield make(' '+c+'\xa0',True,'a_1-z'),0
 for label in ('x'*256,'word '*51+'x','Я'*256,'\xa0'*256,'  '+('*'*253)+' '):yield make(label,True,'a'+'0'*31),0
 rng=random.Random(2162026)
 for i in range(250):
  width=78 if i%2 else 0;n=rng.randrange(0,65 if width==78 else 257)
  s=''.join(rng.choices(ALPHABET+' '*30+'\xa0'*5,k=n));yield make(s,bool(i%3),'fragment_012'),width
 # Prefix escape patterns and skipwrap through permitted whitespace.
 for prefix in ('-','+','*','**','--','---','0.','1.','999.','012.','-a','*a'):
  for sp in ('',' ','\xa0','  '):
   for tail in ('','x',' x '):yield make(sp+prefix+sp+tail,True),78;yield make(sp+prefix+sp+tail),0

def atomic_statements():
 good=make('hello')
 yield from [f'H({good!r},None)',f'H({good!r},baseurl="")',f'H({good!r},bodywidth=None)',f'H({good!r},bodywidth=78)',f'H({good!r},bodywidth=False)',f'H({good!r},bodywidth=+0)',f'H({good!r},bodywidth=0,baseurl="")',f'H({good!r},**{{"bodywidth":0}})',f'H(html={good!r})',f'H(*[{good!r}])',f'H({good!r}+"")',f's={good!r}\nH(s)', 'H()', 'H(1)','H(None)','H(b"<p>x</p>")','H(open("MUST_NOT_EXIST","w"))','from html2text import *','from html2text import HTML2Text','import html2text as print','from html2text import html2text as __builtins__','H=2','M=2','html2text=2']
 for bad in ('','hello','<P>x</P>','<p>x</P>','<p >x</p>','<p id="x">x</p>',' <p>x</p>','<p>x</p> ','<p>x</p><p>y</p>','<p><b>x</b></p>','<p><script>x</script></p>','<p><img src="x"></p>','<p><!--x--></p>','<p>&amp;</p>','<p>&nbsp;</p>','<p>&#65;</p>','<p><a href="https://example.test/">x</a></p>','<p><a href="/relative">x</a></p>','<p><a href="#">x</a></p>','<p><a href="#A">x</a></p>','<p><a href="#1">x</a></p>','<p><a href="#a.b">x</a></p>','<p><a href="#a/b">x</a></p>','<p><a href="#a" title="x">x</a></p>','<p><a href=\'#a\'>x</a></p>','<p><a href="#a">x</a>y</p>','<p>x<a href="#a">y</a></p>','<p><a href="#a">x</p>','<p><a href="#a">x</a></a></p>','<p><a href="#a"><b>x</b></a></p>',make('x',True,'a'*33),make('x'*65),make('Я'*65),make(' '+ 'x'*64),make('x\t'),make('x\n'),make('x\r'),make('x\0'),make('x\x7f'),make('x\x85'),make('x\u0200'),make('x\u2028'),make('x\u202f'),make('x😀'),make('x\ud800'),*(make('x'+c) for c in '<>&/\\:@[]`|')):yield expr(bad)
 for bad in (make('x'*257),make('Я'*257,True),make(' '*257),'<p><a href="#a">'+('x'*4097)+'</a></p>'):yield expr(bad,0)

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-html2text-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native';deps=folder/'reference'
  with zipfile.ZipFile(wheel) as z:
   for n in z.namelist():assert not Path(n).is_absolute() and '..' not in Path(n).parts,n
   z.extractall(deps)
  refenv=env|{'PYTHONPATH':str(deps)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import html2text,sys; assert html2text.__version__==(2025,4,15) and sys.argv[1] in html2text.__file__",deps],refenv);require(probe)
  for start in range(0,len(docs),32):
   batch=docs[start:start+32];parts=[]
   for i,(source,width) in enumerate(batch):parts.append('print('+expr(source,width,['H','M.html2text','html2text.html2text'][i%3])+',end="")')
   src.write_text(HEADER+'\n'.join(parts)+'\n',encoding='utf-8');want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_html2text' in rust.read_bytes();src.unlink()
   for flags in ([],['-O']):
    require(run([rustc,'--edition=2021',*flags,rust,'-o',exe]));got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout,(start,len(got.stdout),len(want.stdout),got.stdout[:500],want.stdout[:500]);sha.update(got.stdout);total+=len(got.stdout);runs+=1
  for stmt in atomic_statements():
   src.write_text(HEADER+stmt+'\n')
   for mode in ('stdout','absent','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'UNCHANGED')
    got=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])]);assert got.returncode and not got.stdout and b'Traceback' not in got.stderr and b'input.py:' in got.stderr,(stmt[:200],mode,got.stdout[-800:],got.stderr)
    if mode=='existing':assert rust.read_bytes()==b'UNCHANGED'
    else:assert not rust.exists()
    assert not (folder/'MUST_NOT_EXIST').exists();atomics+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
  for decl in HEADER.splitlines()+['from html2text import html2text']:
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_html2text' not in got.stdout
 print(f'PASS html2text: {len(docs)} reference documents, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomics} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
