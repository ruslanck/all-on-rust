"""Pinned PyPNG grayscale8 strict PNG projection parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,struct,subprocess,sys,tempfile,zlib
from pathlib import Path
PIN='4a43e969b8f5aaafb2a415536c1a8ec7e341cd6a3f957fd5b5f32a4cfeed902c'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import png\nimport png as P\nfrom png import Reader as R\n'
SIG=b'\x89PNG\r\n\x1a\n'
def chunk(kind,payload):
 return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
def ihdr(w,h,bit=8,color=0,comp=0,filt=0,inter=0):
 return chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,bit,color,comp,filt,inter))
def pack(w,h,raw,level=6,strategy=zlib.Z_DEFAULT_STRATEGY,split=0):
 co=zlib.compressobj(level,zlib.DEFLATED,15,8,strategy);data=co.compress(raw)+co.flush()
 blocks=[data] if not split else [data[i:i+split] for i in range(0,len(data),split)]
 return SIG+ihdr(w,h)+b''.join(chunk(b'IDAT',b) for b in blocks)+chunk(b'IEND',b'')
def paeth(a,b,c):
 p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
 return a if pa<=pb and pa<=pc else b if pb<=pc else c
def encode(rows,filters,level=6,strategy=zlib.Z_DEFAULT_STRATEGY,split=0):
 w,h=len(rows[0]),len(rows);prior=[0]*w;raw=bytearray()
 for row,f in zip(rows,filters):
  raw.append(f)
  for i,v in enumerate(row):
   a=row[i-1] if i else 0;b=prior[i];c=prior[i-1] if i else 0
   pred=(0,a,b,(a+b)//2,paeth(a,b,c))[f];raw.append((v-pred)&255)
  prior=row
 return pack(w,h,bytes(raw),level,strategy,split)
def docs():
 rng=random.Random(1872026)
 for w,h in [(1,1),(3,2),(1,8),(8,1),(17,19),(256,1),(1,256),(256,256)]:
  rows=[[rng.randrange(256) for _ in range(w)] for _ in range(h)]
  for f in range(5):
   yield encode(rows,[f]*h,level=f+1,strategy=zlib.Z_FIXED if f%2 else zlib.Z_DEFAULT_STRATEGY),w,h,rows
 for w,h in [(5,7),(9,9)]:
  rows=[[(x+y*17)%256 for x in range(w)] for y in range(h)]
  for strategy in (zlib.Z_DEFAULT_STRATEGY,zlib.Z_FIXED,zlib.Z_HUFFMAN_ONLY,zlib.Z_RLE):
   for level in (0,1,6,9):
    yield encode(rows,[y%5 for y in range(h)],level,strategy,split=7),w,h,rows
 for i in range(250):
  w,h=rng.randrange(1,21),rng.randrange(1,15);rows=[[rng.randrange(256) for _ in range(w)] for _ in range(h)]
  yield encode(rows,[rng.randrange(5) for _ in range(h)],rng.randrange(10),rng.choice((zlib.Z_DEFAULT_STRATEGY,zlib.Z_FIXED,zlib.Z_RLE,zlib.Z_HUFFMAN_ONLY)),rng.choice((0,0,3,7,23))),w,h,rows
def base(wire,ctor='R'):
 return f'{ctor}(bytes={wire!r}).read()'
def rowexpr(wire,idx,ctor='R',rows_index=2):
 return f'list(list({base(wire,ctor)}[{rows_index}])[{idx}])'
def atomic_statements():
 wire=encode([[1,2],[3,4]],[0,3]);b=base(wire);ctor=f'R(bytes={wire!r})'
 yield from [ctor,b,b+'[2]',b+'[3]',b+'[True]',b+'[4]',b+'[-5]',b+'[:]',b+'[1.0]',
  b+'[3]["unknown"]',b+'[3]["size"]',b+'[3]["greyscale"][0]',b+'[3]["size"][2]',b+'[3]["size"][True]',b+'[3][0]',b+'[0]["size"]',
  b+'[3].get("greyscale")','list('+b+'[2])','list('+b+'[2])[0]','next('+b+'[2])','list(next('+b+'[2]))',
  'list(list('+b+'[2])[256])','list(list('+b+'[2])[-257])','list(list('+b+'[2])[True])','list(list('+b+'[2])[:])',
  'list(list('+b+'[1])[0])','list(list('+b+'[2])[0],0)','list(list('+b+'[2],0)[0])',
  f'R({wire!r}).read()[0]',f'R(bytes={wire!r},file=None).read()[0]',f'R(filename="MUST_NOT_EXIST").read()[0]',
  f'R(bytes={wire!r}).read(1)[0]',f'R(bytes={wire!r}).asRGBA()[0]',f'R(bytes={wire!r}).read(flat=True)[0]',
  'R(bytes="PNG").read()[0]','R(bytes=None).read()[0]','R(bytes=open("MUST_NOT_EXIST","w")).read()[0]',
  f'R(bytes={wire!r}+b"").read()[0]',f'R(**{{"bytes":{wire!r}}}).read()[0]',f'R(bytes={wire!r},**{{}}).read()[0]',
  f'wire={wire!r}\nR(bytes=wire).read()[0]',f'key=0\n{b}[key]',f'key="alpha"\n{b}[3][key]',
  f'idx=0\nlist(list({b}[2])[idx])','from png import *','from png import Writer','import png as list','from png import Reader as __builtins__','R=2','P=2','png=2',
  f'list=2\n{rowexpr(wire,0)}',f'{rowexpr(wire,0)}\nlist=2',f'__builtins__=1\n{rowexpr(wire,0)}']
def runtime_docs():
 good=encode([[1,2],[3,4]],[0,3]);data=zlib.compress(b'\x00\x01\x02\x00\x03\x04')
 for i in (0,1,7,8,15,24,32,len(good)-1):yield good[:i]
 yield b'';yield b'bad'+good;yield good+b'X'
 for i in (0,7,16,24,29,30,32,len(good)-1):
  b=bytearray(good);b[i]^=1;yield bytes(b)
 for w,h,bit,col,comp,fi,it in ((0,1,8,0,0,0,0),(1,0,8,0,0,0,0),(257,1,8,0,0,0,0),(1,257,8,0,0,0,0),(2,2,16,0,0,0,0),(2,2,1,0,0,0,0),(2,2,8,2,0,0,0),(2,2,8,4,0,0,0),(2,2,8,3,0,0,0),(2,2,8,0,1,0,0),(2,2,8,0,0,1,0),(2,2,8,0,0,0,1)):
  yield SIG+ihdr(w,h,bit,col,comp,fi,it)+chunk(b'IDAT',data)+chunk(b'IEND',b'')
 for raw in (b'',b'\x00\x01',b'\x05\x01\x02\x00\x03\x04',b'\x00\x01\x02\x00\x03\x04\x00'):
  yield pack(2,2,raw)
 for d in (data[:-1],bytes([data[0]^1])+data[1:],data[:-1]+bytes([data[-1]^1]),data+b'X',data+data):
  yield SIG+ihdr(2,2)+chunk(b'IDAT',d)+chunk(b'IEND',b'')
 yield SIG+ihdr(2,2)+chunk(b'IEND',b'')
 yield SIG+ihdr(2,2)+chunk(b'IDAT',data)
 yield SIG+ihdr(2,2)+chunk(b'IDAT',data)+chunk(b'IEND',b'X')
 yield SIG+ihdr(2,2)+chunk(b'tEXt',b'A\0B')+chunk(b'IDAT',data)+chunk(b'IEND',b'')
 yield SIG+ihdr(2,2)+chunk(b'IDAT',data[:3])+chunk(b'tEXt',b'A\0B')+chunk(b'IDAT',data[3:])+chunk(b'IEND',b'')
 yield SIG+ihdr(2,2)+ihdr(2,2)+chunk(b'IDAT',data)+chunk(b'IEND',b'')
 yield SIG+ihdr(2,2)+chunk(b'IDAT',b'')*1024+chunk(b'IDAT',data)+chunk(b'IEND',b'')
 yield SIG+ihdr(2,2)+chunk(b'IDAT',zlib.compress(b'\0'*(4_194_305)))+chunk(b'IEND',b'')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-pypng-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  refenv=env|{"PYTHONPATH":str(wheel)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import png,sys; assert png.__version__=='0.20220715.0'; assert sys.argv[1] in png.__file__",str(wheel)],refenv);require(probe)
  values=list(docs())
  # One huge literal per row projection, split by image size to bound generated source.
  batches=[];small=[]
  for item in values:
   if len(item[0])>8192:
    if small:batches.append(small);small=[]
    batches.append([item])
   else:
    small.append(item)
    if len(small)==12:batches.append(small);small=[]
  if small:batches.append(small)
  for number,batch in enumerate(batches):
   snippets=[]
   for j,(wire,w,h,rows) in enumerate(batch):
    ctor=['png.Reader','P.Reader','R'][j%3];b=base(wire,ctor)
    projections=[b+'[0]',b+'[-3]',b+'[3]["greyscale"]',b+'[-1]["alpha"]',b+'[3]["planes"]',b+'[-1]["bitdepth"]',b+'[3]["interlace"]',b+'[3]["size"][0]',b+'[-1]["size"][-1]',rowexpr(wire,0,ctor),rowexpr(wire,-1,ctor,-2)]
    if h>2:projections.append(rowexpr(wire,h//2,ctor))
    # For larger images retain actual row projection + one dimension.
    if len(wire)>8192:projections=[b+'[0]',rowexpr(wire,-1,ctor)]
    for expr in projections:snippets.append('print('+expr+')')
   src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_pypng' in rust.read_bytes() and b'mod py_png_decode' in rust.read_bytes()
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got)
    assert not got.stderr and got.stdout==want.stdout,(number,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(batch)
  for i,wire in enumerate(runtime_docs()):
   # Unsupported data is never read by reference; every native projection validates complete wire.
   b=base(wire)
   expression=[b+'[0]',b+'[3]["greyscale"]',rowexpr(wire,0)][i%3]
   src.write_text(HEADER+'print('+expression+')\n');require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and b'PyPNG subset PNG error' in r.stderr,(i,r.returncode,r.stderr)
    bad+=1
  wire=encode([[1,2],[3,4]],[0,4])
  for idx in (-256,-3,2,255):
   src.write_text(HEADER+'print('+rowexpr(wire,idx)+')\n')
   want=run([sys.executable,'-S',src],refenv);assert want.returncode!=0 and not want.stdout and b'IndexError: list index out of range' in want.stderr
   require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and b'IndexError: list index out of range' in r.stderr
    bad+=1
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
  for decl in ('import png\n','import png as P\n','from png import Reader\n','from png import Reader as R\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_pypng' not in got.stdout and b'mod py_png_decode' not in got.stdout
 print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural/index failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
