"""Pinned Segno 1.6.6 exact QR1-L byte mask0 matrix parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN='28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import segno\nimport segno as S\nfrom segno import make_qr as P\n'
CFG={'version':1,'error':'L','mode':'byte','mask':0,'boost_error':False,'encoding':'iso-8859-1'}
def matrix(data,ctor='P',cfg=CFG):
 return ctor+'('+repr(data)+','+','.join(k+'='+repr(v) for k,v in cfg.items())+').matrix'
def docs():
 yield from ('Hello','A','a','12345678901234567','ABCDEFGHIJKLMNOPQ','https://example.x','\x00','\x7f','\x01\x00\r\n\t','0','0123456789','A B + C',
             bytes(range(17)),bytes([127])*17,b'a'*16,b'a'*17,b'0'*17,b'\x00'*17)
 rng=random.Random(1962026)
 for n in range(1,18):
  for mode in range(9):
   payload=bytes(rng.randrange(128) for _ in range(n))
   yield payload if mode%2==0 else payload.decode('ascii')
 for b in range(128):yield bytes([b])
def direct_payloads():
 for a in range(128):
  yield bytes([a])
  for b in range(128):yield bytes([a,b])
 rng=random.Random(196)
 for n in range(1,18):
  yield bytes([0])*n;yield bytes([127])*n;yield bytes(range(n))
  for i in range(64):yield bytes(rng.randrange(128) for _ in range(n))
def atomic_statements():
 b=matrix('Hello');ctor=b[:-7];keys=list(CFG)
 yield from [ctor,b,b+'[0]',b+'[21][0]',b+'[-22][0]',b+'[0][21]',b+'[0][-22]',b+'[True][0]',b+'[0][False]',b+'[1.0][0]',b+'[0][1.0]',
  b+'[:][0]',b+'[0][:]',b+'[0][0][0]','list('+b+')','tuple('+b+'[0])','list('+b+'[0],0)','len('+b+'[0],0)','len('+b+'[21])',
  ctor+'.symbol_size()',ctor+'.matrix_iter()',ctor+'.save("MUST_NOT_EXIST")',ctor+'.version',
  'P("Hello").matrix[0][0]',
  'P(content="Hello",'+','.join(k+'='+repr(v) for k,v in CFG.items())+').matrix[0][0]',
  matrix('',cfg=CFG)+'[0][0]',matrix(b'')+'[0][0]',matrix('X'*18)+'[0][0]',matrix(b'X'*18)+'[0][0]',
  matrix('é')+'[0][0]',matrix(b'\x80')+'[0][0]',matrix('😀')+'[0][0]',matrix('\ud800')+'[0][0]',
  matrix(123)+'[0][0]',matrix(None)+'[0][0]',matrix(True)+'[0][0]',
  'P(open("MUST_NOT_EXIST","w"),'+','.join(k+'='+repr(v) for k,v in CFG.items())+').matrix[0][0]',
  'P("Hello"+"",'+','.join(k+'='+repr(v) for k,v in CFG.items())+').matrix[0][0]',
  'P("Hello",'+','.join(k+'='+repr(v) for k,v in CFG.items())+',**{}).matrix[0][0]',
  'P("Hello",'+','.join(k+'='+repr(v) for k,v in CFG.items())+',eci=False).matrix[0][0]',
  'from segno import *','from segno import make','from segno import make_micro','import segno as list','from segno import make_qr as __builtins__',
  'P=2','S=2','segno=2',
  'data="Hello"\nP(data,'+','.join(k+'='+repr(v) for k,v in CFG.items())+').matrix[0][0]',
  'i=0\n'+b+'[i][0]', 'i=0\n'+b+'[0][i]',
  'list=2\nlist('+b+'[0])','list('+b+'[0])\nlist=2','__builtins__=1\nlen('+b+')']
 for k in keys:
  yield matrix('Hello',cfg={x:y for x,y in CFG.items() if x!=k})+'[0][0]'
  v=CFG[k]
  yield matrix('Hello',cfg=CFG|{k:1 if type(v) is bool else False})+'[0][0]'
 yield matrix('Hello',cfg=CFG|{'version':2})+'[0][0]'
 yield matrix('Hello',cfg=CFG|{'error':'M'})+'[0][0]'
 yield matrix('Hello',cfg=CFG|{'mode':'numeric'})+'[0][0]'
 yield matrix('Hello',cfg=CFG|{'mask':1})+'[0][0]'
 yield matrix('Hello',cfg=CFG|{'boost_error':True})+'[0][0]'
 yield matrix('Hello',cfg=CFG|{'encoding':'utf-8'})+'[0][0]'
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 sha=hashlib.sha256();count=compiles=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-segno-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  refenv=env|{"PYTHONPATH":str(wheel)}
  def run(argv,e=env,input_data=None):
   return subprocess.run([str(x) for x in argv],cwd=folder,env=e,capture_output=True,timeout=240,**({'input':input_data} if input_data is not None else {'stdin':subprocess.DEVNULL}))
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import segno,sys; assert segno.__version__=='1.6.6'; assert sys.argv[1] in segno.__file__",str(wheel)],refenv);require(probe)
  values=list(docs())
  for start in range(0,len(values),12):
   snippets=[]
   for j,data in enumerate(values[start:start+12]):
    ctor=['segno.make_qr','S.make_qr','P'][j%3];b=matrix(data,ctor,CFG if j%2==0 else dict(reversed(list(CFG.items()))))
    # Every actual document renders all 441 cells as integer rows.
    snippets += [f'print(list({b}[{i-21 if i%2 else i}]))' for i in range(21)]
    snippets += [f'print(len({b}),len({b}[-1]),{b}[0][0],{b}[-1][-1],{b}[10][-11])']
   src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_segno' in rust.read_bytes() and rust.read_bytes().count(b'mod py_qr_v1 {')==1
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(values[start:start+12])
  for line in atomic_statements():
   src.write_text(HEADER+line+'\n')
   for mode in ('stdout','new','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'old')
    r=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])])
    assert r.returncode!=0 and not r.stdout and b'input.py:' in r.stderr,(line[:100],r.returncode,r.stderr)
    assert rust.read_bytes()==b'old' if mode=='existing' else not rust.exists()
    assert not (folder/'MUST_NOT_EXIST').exists();atomics+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
  for decl in ('import segno\n','import segno as S\n','from segno import make_qr\n','from segno import make_qr as P\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_segno' not in got.stdout and b'mod py_qr_v1' not in got.stdout
  # Independent exact matrix raw-byte protocol for all ASCII singleton/pair
  # payloads, plus bounded random/boundary lengths. Reference is generated live.
  payloads=list(direct_payloads());framed=b''.join(bytes([len(d)])+d for d in payloads)
  refscript="""import segno,sys
b=sys.stdin.buffer.read();o=sys.stdout.buffer
i=0
while i<len(b):
 n=b[i];i+=1;data=b[i:i+n];i+=n
 qr=segno.make_qr(data,version=1,error='L',mode='byte',mask=0,boost_error=False,encoding='iso-8859-1')
 o.write(b''.join(qr.matrix))
"""
  want=run([sys.executable,'-S','-c',refscript],refenv,framed);require(want);assert not want.stderr and len(want.stdout)==441*len(payloads)
  native=(converter.parent/'native'/'qr_v1.rs').read_text()
  rust.write_text('mod qr{\n'+native+'\n}\nuse std::io::{self,Read,Write};fn main(){let mut b=Vec::new();io::stdin().read_to_end(&mut b).unwrap();let mut o=io::BufWriter::new(io::stdout().lock());let mut i=0;while i<b.len(){let n=b[i]as usize;i+=1;let m=qr::encode_with_padding(&b[i..i+n],true).unwrap();i+=n;for row in m{for bit in row{o.write_all(&[u8::from(bit)]).unwrap();}}}}\n')
  for opt in ('0','3'):
   require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
   got=run([exe],env|{'PATH':''},framed);require(got);assert not got.stderr and got.stdout==want.stdout
  direct_sha=hashlib.sha256(want.stdout).hexdigest()
 print(f'PASS {count} full reference matrices, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}; {len(payloads)} direct matrices each debug/opt {len(want.stdout)} exact bits-as-bytes SHA {direct_sha}')
if __name__=='__main__':main()
