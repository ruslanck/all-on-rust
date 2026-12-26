"""Pinned FontTools original minimal synthetic SFNT cmap parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
PIN="20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import fontTools.ttLib\nimport fontTools.ttLib as T\nfrom fontTools import ttLib as L\nfrom fontTools.ttLib import TTFont as F\nimport io\nfrom io import BytesIO as B\n"
def U16(*v):return struct.pack('>'+'H'*len(v),*v)
def U32(*v):return struct.pack('>'+'I'*len(v),*v)
def pad(b):return b+b'\0'*(-len(b)%4)
def checksum(b):return sum(struct.unpack('>'+'I'*(len(pad(b))//4),pad(b)))&0xffffffff
def font(names,mapping):
 n=len(names)+1
 # Fixed no-outline scaffold with short loca and zero contours/instructions.
 head=U32(0x00010000,0x00010000,0,0x5F0F3CF5)+U16(0,1000)+struct.pack('>QQ',0xd0000000,0xd0000000)+U16(0,0,0,0,0,8,2,0,0)
 assert len(head)==54
 maxp=U32(0x00010000)+U16(n)+U16(*([0]*13))
 post=U32(0x00020000)+b'\0'*28+U16(n)+U16(0,*range(258,258+len(names)))+b''.join(bytes([len(s)])+s.encode('ascii') for s in names)
 cmap=U16(0,1,3,10)+U32(12)+U16(12,0)+U32(16+12*len(mapping),0,len(mapping))+b''.join(U32(cp,cp,gid) for cp,gid in sorted(mapping.items()))
 tables={b'head':head,b'maxp':maxp,b'post':post,b'cmap':cmap,b'loca':b'\0'*(2*(n+1)),b'glyf':b''}
 return assemble(tables)
def assemble(tables):
 tables=dict(tables);head=bytearray(tables[b'head']);head[8:12]=b'\0'*4;tables[b'head']=bytes(head)
 header=U32(0x00010000)+U16(6,64,2,32);entries=[];payload=[];at=12+16*len(tables);head_offset=None
 for tag,body in sorted(tables.items()):
  entries.append(tag+U32(checksum(body),at,len(body)))
  if tag==b'head':head_offset=at
  p=pad(body);payload.append(p);at+=len(p)
 wire=bytearray(header+b''.join(entries)+b''.join(payload))
 wire[head_offset+8:head_offset+12]=U32((0xb1b0afba-checksum(wire))&0xffffffff)
 assert checksum(wire)==0xb1b0afba
 return bytes(wire)
def base(wire,ctor='F',stream='B'):
 return f'{ctor}({stream}({wire!r}),checkChecksums=2).getBestCmap()'
def docs():
 rng=random.Random(1902026)
 yield font([],{}),{}
 yield font(['Glyph_A','hello'],{65:1,129408:2}),{65:'Glyph_A',129408:'hello'}
 yield font(['A'],{0:1,65:1,0x10ffff:1}),{0:'A',65:'A',0x10ffff:'A'}
 names=['g'+str(i) for i in range(63)];m={i:1+(i%63) for i in range(64)}
 yield font(names,m),{cp:names[g-1] for cp,g in m.items()}
 names=['A'+'z'*31,'B','C'];m={0xd7ff:1,0xe000:2,0xffff:3,0x10000:1,0x10ffff:3}
 yield font(names,m),{cp:names[g-1] for cp,g in m.items()}
 letters='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
 chars=letters+'0123456789_'
 for _ in range(275):
  n=rng.randrange(1,35)
  names=[rng.choice(letters)+''.join(rng.choice(chars) for _ in range(rng.randrange(1,20)))+'_'+str(i) for i in range(n)]
  keys=set()
  for i in range(rng.randrange(0,65)):
   cp=rng.randrange(0x110000)
   if not 0xd800<=cp<=0xdfff:keys.add(cp)
  m={cp:rng.randrange(1,n+1) for cp in sorted(keys)}
  yield font(names,m),{cp:names[g-1] for cp,g in m.items()}
def atomic_statements():
 wire=font(['A'],{65:1});b=base(wire);ctor=f'F(B({wire!r}),checkChecksums=2)'
 yield from [ctor,b,b+'[True]',b+'[-1]',b+'[1114112]',b+'[55296]',b+'[57343]',b+'["65"]',b+'[65.0]',b+'[:]',b+'.get(65)',b+'.keys()',
  f'F(B({wire!r})).getBestCmap()[65]',f'F(B({wire!r}),checkChecksums=True).getBestCmap()[65]',
  f'F(B({wire!r}),checkChecksums=1).getBestCmap()[65]',f'F(B({wire!r}),2).getBestCmap()[65]',
  f'F(B({wire!r}),checkChecksums=2,lazy=True).getBestCmap()[65]',f'F(B({wire!r}),checkChecksums=2,**{{}}).getBestCmap()[65]',
  f'F(file=B({wire!r}),checkChecksums=2).getBestCmap()[65]',
  f'F({wire!r},checkChecksums=2).getBestCmap()[65]',f'F("MUST_NOT_EXIST",checkChecksums=2).getBestCmap()[65]',
  f'F(open("MUST_NOT_EXIST","w"),checkChecksums=2).getBestCmap()[65]',f'F(B(initial_bytes={wire!r}),checkChecksums=2).getBestCmap()[65]',
  f'F(B({wire!r}+b""),checkChecksums=2).getBestCmap()[65]',f'F(B(*[{wire!r}]),checkChecksums=2).getBestCmap()[65]',
  'F(B("text"),checkChecksums=2).getBestCmap()[65]','F(B(),checkChecksums=2).getBestCmap()[65]',
  ctor+'.getGlyphOrder()[0]',ctor+'.getBestCmap(1)[65]',ctor+'.getBestCmap(cmapPreferences=[])[65]',
  'from fontTools import TTFont','from fontTools.ttLib import *','from fontTools.ttLib import TTCollection','import fontTools','import fontTools.ttLib as len',
  'from fontTools.ttLib import TTFont as __builtins__','F=1','T=1','L=1','fontTools=1',
  f'x={wire!r}\nF(B(x),checkChecksums=2).getBestCmap()[65]',f'x=65\n{b}[x]',
  f'x=2\nF(B({wire!r}),checkChecksums=x).getBestCmap()[65]',f'x=B({wire!r})\nF(x,checkChecksums=2).getBestCmap()[65]',
  f'__builtins__=1\nlen({b})',f'len=1\nlen({b})',base(b'x'*16385)+'[65]']
def tables_of(wire):
 return {tag:wire[off:off+n] for tag,_,off,n in (struct.unpack_from('>4sIII',wire,12+16*i) for i in range(6))}
def runtime_docs():
 good=font(['A','B'],{65:1,0x1f980:2});tables=tables_of(good)
 yield b'';yield b'bad';yield good+b'\0'*4
 for n in (1,11,12,107,108,len(good)-1,len(good)-4):yield good[:n]
 for off in (0,5,8,12,16,20,24,107,len(good)-1):
  b=bytearray(good);b[off]^=1;yield bytes(b)
 for tag,off,data in [(b'head',0,U32(0x00020000)),(b'head',12,U32(0)),(b'head',50,U16(1)),
                      (b'maxp',0,U32(0x00005000)),(b'maxp',4,U16(0)),(b'maxp',4,U16(65)),(b'maxp',6,U16(1)),
                      (b'loca',0,U16(1)),(b'post',0,U32(0x00030000)),(b'post',32,U16(2)),(b'post',34,U16(1)),(b'post',36,U16(259)),
                      (b'post',40,b'\0'),(b'post',41,b'/'),(b'post',43,b'A'),
                      (b'cmap',2,U16(2)),(b'cmap',4,U16(0)),(b'cmap',6,U16(1)),(b'cmap',8,U32(16)),(b'cmap',12,U16(4)),
                      (b'cmap',14,U16(1)),(b'cmap',16,U32(44)),(b'cmap',20,U32(1)),(b'cmap',24,U32(65)),
                      (b'cmap',28,U32(0xd800)),(b'cmap',32,U32(66)),(b'cmap',36,U32(0)),(b'cmap',36,U32(3)),
                      (b'cmap',40,U32(65)),(b'cmap',44,U32(65))]:
  b=bytearray(tables[tag]);b[off:off+len(data)]=data;yield assemble(tables|{tag:bytes(b)})
 yield assemble(tables|{b'glyf':b'\0'*4})
 yield assemble(tables|{b'loca':b'\0'*4})
 yield assemble(tables|{b'post':tables[b'post']+b'\0'})
 yield assemble(tables|{b'cmap':tables[b'cmap']+b'\0'})
 yield font(['A','A'],{65:1})
 yield font(['A-B'],{65:1})
 yield font(['A'*33],{65:1})
 yield font(['A'],{0xd800:1})
 yield font(['A'],{0x110000:1})
 yield font(['A'],{65:0})
 yield font(['A'],{i:1 for i in range(65)})
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-fonttools-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  refenv=env|{"PYTHONPATH":str(wheel)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import fontTools,sys; assert fontTools.__version__=='4.69.1'; assert sys.argv[1] in fontTools.__file__",str(wheel)],refenv);require(probe)
  values=list(docs())
  for start in range(0,len(values),12):
   snippets=[]
   for j,(wire,m) in enumerate(values[start:start+12]):
    ctor=['fontTools.ttLib.TTFont','T.TTFont','L.TTFont','F'][j%4];stream=['io.BytesIO','B'][j%2]
    b=base(wire,ctor,stream);snippets.append('print(len('+b+'))')
    keys=list(m)
    for cp in (keys if len(keys)<=4 else [keys[0],keys[1],keys[len(keys)//2],keys[-1]]):snippets.append(f'print({b}[{cp}])')
   src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_fonttools' in rust.read_bytes()
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(values[start:start+12])
  for i,wire in enumerate(runtime_docs()):
   b=base(wire);expression=b+'[65]' if i%2 else 'len('+b+')'
   src.write_text(HEADER+'print('+expression+')\n');require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and b'FontTools subset SFNT error' in r.stderr,(i,r.returncode,r.stderr)
    bad+=1
  wire=font(['A'],{65:1});b=base(wire)
  for key in (0,66,0x10ffff):
   src.write_text(HEADER+f'print({b}[{key}])\n')
   want=run([sys.executable,'-S',src],refenv);token=f'KeyError: {key}'.encode();assert want.returncode!=0 and not want.stdout and token in want.stderr
   require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and token in r.stderr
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
  for decl in ('import fontTools.ttLib\n','import fontTools.ttLib as T\n','from fontTools import ttLib\n','from fontTools import ttLib as L\n','from fontTools.ttLib import TTFont\n','from fontTools.ttLib import TTFont as F\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_fonttools' not in got.stdout
 print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural/key failures, {atomics} atomic rejects, 6 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
