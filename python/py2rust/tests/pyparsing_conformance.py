"""Pinned pyparsing bounded Word(nums) reference parity."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import pyparsing\nimport pyparsing as P\nfrom pyparsing import Word as W, nums as N\n'
WS=' \t\r\n'
def result(source,all_=None,ctor='W',nums='N'):
 return f'{ctor}({nums}).parse_string({source!r}'+(f',parse_all={all_!r}' if all_ is not None else '')+')'
def cases():
 for n in ('0','0000','123','0012','9'*64,'0'*64,'1234567890'*6+'1234'):
  for start in ('',' ','\t','\n','\r',' \t\r\n','\r\n  \t'):
   for tail in ('',' ','\t\n\r',' x','abc',' 0123',',!<>','\r\n  a'):
    yield start+n+tail,None,n;yield start+n+tail,False,n
    if not tail.strip(WS):yield start+n+tail,True,n
 for c in ''.join(chr(i) for i in range(32,127) if not chr(i).isdigit()):
  yield '001'+c,False,'001';yield '001 '+c,None,'001'
 for s,n in [(' '*1023+'9','9'),('7'+' '*1023,'7'),('9'*64+'a'*960,'9'*64),('\t'*960+'9'*64,'9'*64),('0'+'\r\n'*511+' ','0')]:
  yield s,False,n
  if not s.lstrip(WS)[len(n):].strip(WS):yield s,True,n
 rng=random.Random(2202026)
 alphabet=''.join(chr(i) for i in range(32,127))+WS
 for i in range(250):
  n=''.join(rng.choices('0123456789',k=rng.randrange(1,65)));start=''.join(rng.choices(WS,k=rng.randrange(0,40)))
  tail=''.join(rng.choices(WS,k=rng.randrange(0,30))) if i%2 else rng.choice(' abc.,!\t\n\r')+''.join(rng.choices(alphabet,k=rng.randrange(0,60)))
  yield start+n+tail,True if i%2 else False,n

def atomic_statements():
 good=result('123',True)
 yield from [good,'len('+good+',0)',good+'[1]',good+'[-2]',good+'[False]',good+'[1.0]',good+'[1-1]',good+'[0:1]',good+'["0"]',good+'.as_list()',good+'.asList()',good+'.dump()',good+'.get_name()',good+'.keys()',f'p={good}\np[0]','W(N)','p=W(N)\np.parse_string("123")[0]','W("0123456789").parse_string("123")[0]','W(N,exact=3).parse_string("123")[0]','W(N, N).parse_string("123")[0]','W(init_chars=N).parse_string("123")[0]','W(N).parseString("123")[0]','W(N).parse_string("123",True)[0]','W(N).parse_string("123",parseAll=True)[0]','W(N).parse_string("123",parse_all=1)[0]','W(N).parse_string("123",parse_all=None)[0]','W(N).parse_string("123",parse_all=not False)[0]','W(N).parse_string("123",**{"parse_all":True})[0]','W(N).parse_string(instring="123")[0]','W(N).parse_string(*["123"])[0]','W(N).parse_string("12"+"3")[0]','W(N).parse_string()[0]','W(N).parse_string(None)[0]','W(N).parse_string(b"123")[0]','W(N).parse_string(123)[0]','W(N).parse_string(open("MUST_NOT_EXIST","w"))[0]','x="123"\nW(N).parse_string(x)[0]','W(N).set_parse_action(print).parse_string("123")[0]','from pyparsing import *','from pyparsing import Literal','import pyparsing as print','from pyparsing import Word as __builtins__','W=2','P=2','N=2','pyparsing=2']
 for s in ('',' ','\t\r\n','x',' x1','-12','+12','.12','a123','１２３','١٢٣','\v123','\f123','\x00123','\x1c123','\xa0123','\u2003123','1\v','1\f','1\x00','1\x7f','1é','1😀','1\ud800','1'*65,'0'*65+'a',' '*1024+'1','1'+' '*1024):yield result(s,False)+'[0]'
 for s in ('123x','123 456','123,','123\r\n a','1\t2','1.2','1+2','1\v','1\xa0'):yield result(s,True)+'[0]'

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-pyparsing-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native';deps=folder/'reference'
  with zipfile.ZipFile(wheel) as z:
   for n in z.namelist():assert not Path(n).is_absolute() and '..' not in Path(n).parts,n
   z.extractall(deps)
  refenv=env|{'PYTHONPATH':str(deps)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import pyparsing,sys; assert pyparsing.__version__=='3.3.4' and sys.argv[1] in pyparsing.__file__ and pyparsing.nums=='0123456789'",deps],refenv);require(probe)
  for start in range(0,len(docs),24):
   batch=docs[start:start+24];parts=['print(pyparsing.nums,P.nums,N)'];expected=['0123456789 0123456789 0123456789']
   for i,(source,all_,token) in enumerate(batch):
    ctor,nums=[('W','N'),('P.Word','P.nums'),('pyparsing.Word','N'),('W','pyparsing.nums')][i%4]
    e=result(source,all_,ctor,nums);idx=['0','-1','+0','-0'][i%4];parts.append('print('+e+'['+idx+'],len('+e+'))');expected.append(token+' 1')
   src.write_text(HEADER+'\n'.join(parts)+'\n',encoding='utf-8');want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr and want.stdout==('\n'.join(expected)+'\n').encode('utf-8')
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_pyparsing' in rust.read_bytes();src.unlink()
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
  for decl in HEADER.splitlines()+['from pyparsing import Word','from pyparsing import nums']:
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_pyparsing' not in got.stdout
 print(f'PASS pyparsing: {len(docs)} reference documents, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomics} atomic rejects, 5 inert imports')
if __name__=='__main__':main()
