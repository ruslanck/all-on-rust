"""Pinned frontmatter 1.3.0 bounded literal front matter reference parity."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS={'python_frontmatter-1.3.0-py3-none-any.whl':'9f7dd9260bec99044219159a329f64f039087f9d1a2124c9442556f2fe6f82ec','pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl':'16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426'}
ROOT=Path(__file__).resolve().parents[1]
HEADER='import frontmatter\nimport frontmatter as M\nfrom frontmatter import loads as L\n'
def ordinary(c):
 return 0x20<=ord(c)<=0x7e or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff
def quoted(c):return ordinary(c) and c not in '"\\\u2028\u2029'
def make(fields,body=''):
 lines=[]
 for key,v in fields.items():
  if type(v) is str:assert len(v)<=256 and all(quoted(c) for c in v);scalar='"'+v+'"'
  elif v is None:scalar='null'
  elif type(v) is bool:scalar=str(v).lower()
  else:assert type(v) is int and abs(v)<=999999999999999999;scalar=str(v)
  lines.append(key+': '+scalar+'\n')
 wire='---\n'+''.join(lines)+'---\n'+body
 assert len(wire.encode())<=8192 and len(body.encode())<=4096 and len(fields)<=32
 return wire

def cases():
 yield {},'';yield {},' \n\t\xa0\u2028\u2029\u3000 ';yield {},'  ---\n---\n  body  ';yield {'title':'','draft':False,'count':0,'meta':None},''
 yield {'title':'тест 🐍 & # <- > !tag *alias','n':-999999999999999999,'y':True,'key_2':None},'\t # Heading \n\n Paragraph  \n ---\n\u2003'
 yield {'a':'x '*128},'A'*4096;yield {'a':'😀'*256},'😀'*1024
 yield {f'k{i}':i for i in range(32)},'  body  '
 yield {'k'+'0'*31:'x','a':999999999999999999},'\ufeff\u200b'
 # Unicode boundaries, whitespace, quoting and syntax-like text that is
 # safely literal only inside the double quotes.
 vals=['title: text','null','false','-01','---','# comment','!tag','&anchor','*alias','[1,2]','{x: y}',' leading  trailing ','\ufeff','\U0010ffff','\ue000','\ufffd','\U00010000','\ud7ff','\u2003','\u00a0']
 vals.extend(c for c in (chr(i) for i in range(32,127)) if quoted(c))
 for v in vals:yield {'tag':v,'other':True},' \n '+v+' \n'
 # Total-document exact byte boundary: 32 lines each text256 chars may
 # exceed 8192; adjust the final value to exact 8192 bytes and body empty.
 fields={f'a{i}':'x'*256 for i in range(30)}
 base='---\n'+''.join(k+': "'+v+'"\n' for k,v in fields.items())+'---\n'
 remaining=8192-len(base.encode())
 assert remaining<=4096;yield fields,'A'*remaining
 rng=random.Random(2122026)
 alphabet=[chr(i) for i in range(32,127) if quoted(chr(i))]+['é','Я','😀','\ufeff','\u2003','\U0010ffff','中','\ue000']
 for i in range(130):
  v=''.join(rng.choices(alphabet,k=rng.randrange(0,257)))
  vals=[v,rng.randrange(-999999999999999999,1000000000000000000),bool(i%2),None]
  fields={f'field_{j}':v for j,v in enumerate(vals[:1+i%4])}
  body=' \t '+''.join(rng.choices(alphabet+['\n','\t','\u2028','\u2029','"','\\'],k=rng.randrange(0,120)))+' \n'
  yield fields,body

def express(wire,ctor='L'):return f'{ctor}({wire!r})'
def malformed():
 good=make({'title':'Hello','n':-123,'b':True,'nil':None},'body')
 yield '';yield 'plain';yield good[1:];yield ' '+good;yield good.replace('---\n','----\n',1);yield good.replace('---\n','---\r\n',1);yield good.replace('---\nbody','---body');yield good.replace('---\nbody','---');yield good.replace('---\nbody','--- \nbody')
 for line in ['Title: "x"','1title: "x"','_x: "x"','title-key: "x"','a'*33+': "x"','true: "x"','false: 1','null: 1','yes: 1','no: 1','on: 1','off: 1','a:"x"','a:  "x"','a:\t"x"','a : "x"',' a: "x"','a: "x" ','a: "x" # comment','a: unquoted','a: \'x\'','a: TRUE','a: Null','a: ~','a: yes','a: +1','a: -0','a: 01','a: -01','a: 1.0','a: 1e2','a: 0x10','a: 1234567890123456789','a: -1234567890123456789','a: [1,2]','a: {b: 1}','a: &anchor "x"','a: *anchor','a: !!str "x"','a: !tag x','<<: *x','%YAML 1.1','# comment','a: |','a: >','a: "x\\n"','a: "x"y"','a: "x\x00"','a: "x\r"','a: "x\t"','a: "x\x7f"','a: "x\x85"','a: "x\u2028"','a: "x\u2029"','a: "x\ud800"','a: "x\ufffe"','a: "x\uffff"','a: "'+'x'*257+'"','a: "x"\na: "y"','a: "x"\n\nb: 1','a:']:
  yield '---\n'+line+'\n---\nbody'
 yield '---\n'+''.join(f'a{i}: 1\n' for i in range(33))+'---\n'
 for body in ['a\r','a\x00','a\x1c','a\x7f','a\x85','a\ud800','a\ufffe','a\uffff','x'*4097,'😀'*1025]:yield '---\n---\n'+body
 yield '---\n'+''.join(f'a{i}: "'+('😀'*256)+'"\n' for i in range(9))+'---\n'

def atomic_statements():
 wire=make({'a':1},'body');e=express(wire)
 yield from [e,e+'.metadata',e+'["absent"]',e+'.metadata["absent"]',e+'[True]',e+'[0]',e+'["a"+""]',e+'.metadata.get("a")',e+'.get("a")',e+'.other',e+'.keys()',f'L({wire!r},handler=None).content',f'L({wire!r},0).content',f'L(*[{wire!r}]).content',f'L(text={wire!r}).content',f'L({wire!r}+"").content',f'len({e}.metadata,0)',f'len({e})',f'wire={wire!r}\nL(wire).content',f'post={e}\npost.content','L().content','L(1).content','L(None).content','L(b"x").content','L(open("MUST_NOT_EXIST","w")).content','from frontmatter import *','from frontmatter import load','import frontmatter as print','from frontmatter import loads as __builtins__','L=2','M=2','frontmatter=2']
 for bad in malformed():yield express(bad)+'.content'

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 wheels=[args.reference.resolve()/n for n in PINS]
 for p in wheels:assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-frontmatter-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native';deps=folder/'reference'
  for wheel in wheels:
   with zipfile.ZipFile(wheel) as z:
    for n in z.namelist():assert not Path(n).is_absolute() and '..' not in Path(n).parts,n
    z.extractall(deps)
  refenv=env|{'PYTHONPATH':str(deps)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import frontmatter,yaml,sys,importlib.metadata as m; assert m.version('python-frontmatter')=='1.3.0' and yaml.__version__=='6.0.5' and yaml.__with_libyaml__; assert all(sys.argv[1] in x.__file__ for x in (frontmatter,yaml))",deps],refenv);require(probe)
  for start in range(0,len(docs),12):
   batch=docs[start:start+12];parts=[];expected=[]
   for i,(fields,body) in enumerate(batch):
    e=express(make(fields,body),['L','M.loads','frontmatter.loads'][i%3]);parts.append('print('+e+'.content)');expected.append(body.strip())
    parts.append('print(len('+e+'.metadata))');expected.append(str(len(fields)))
    for j,(k,v) in enumerate(fields.items()):parts.append('print('+e+('.metadata' if j%2==0 else '')+'['+repr(k)+'])');expected.append(str(v))
   src.write_text(HEADER+'\n'.join(parts)+'\n',encoding='utf-8');want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr and want.stdout==('\n'.join(expected)+'\n').encode('utf-8')
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_frontmatter' in rust.read_bytes();src.unlink()
   for flags in ([],['-O']):
    require(run([rustc,'--edition=2021',*flags,rust,'-o',exe]));got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout,(start,len(got.stdout),len(want.stdout));sha.update(got.stdout);total+=len(got.stdout);runs+=1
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
  for decl in HEADER.splitlines()+['from frontmatter import loads']:
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_frontmatter' not in got.stdout
 print(f'PASS frontmatter: {len(docs)} reference documents, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomics} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
