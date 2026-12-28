"""Pinned isolated zarr 3.4.2 canonical MemoryStore/source/native conformance (no installing wheels)."""
import argparse,hashlib,json,pathlib as P,zipfile,stat,tempfile,sys,subprocess,struct,random
H=lambda b:hashlib.sha256(b).hexdigest()
PINS=[{'bytes': 3564197, 'filename': 'numcodecs-0.18.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'members': 50, 'name': 'numcodecs', 'sha256': 'fd96dace7439aa96d85728af6101ff42069189d9d1b3670e258e30d96d2f814c', 'url': 'https://files.pythonhosted.org/packages/d1/42/8bd166db98dcda0d657cd7ffc0463171eeb593486ef7c9c7e18c3edf65fc/numcodecs-0.18.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'version': '0.18.0'}, {'bytes': 101860, 'filename': 'google_crc32c-1.9.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl', 'members': 15, 'name': 'google-crc32c', 'sha256': 'b2372ace4ce7947677e4fed33d779f6453f8f924ba55091ece544048c026a02d', 'url': 'https://files.pythonhosted.org/packages/4d/35/0e41f0f35471ac3cedbc40e18963df05cdd46f8c2fb5939b500c3c0b123b/google_crc32c-1.9.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl', 'version': '1.9.1'}, {'bytes': 182767, 'filename': 'typing_extensions-4.16.0-py3-none-any.whl', 'members': 5, 'name': 'typing-extensions', 'sha256': '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8', 'url': 'https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl', 'version': '4.16.0'}, {'bytes': 381974, 'filename': 'packaging-26.2-py3-none-any.whl', 'members': 27, 'name': 'packaging', 'sha256': '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e', 'url': 'https://files.pythonhosted.org/packages/df/b2/87e62e8c3e2f4b32e5fe99e0b86d576da1312593b39f47d8ceef365e95ed/packaging-26.2-py3-none-any.whl', 'version': '26.2'}, {'bytes': 52770964, 'filename': 'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'members': 924, 'name': 'numpy', 'sha256': '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507', 'url': 'https://files.pythonhosted.org/packages/99/61/522b973ba38987b22a4a71beaed2ea6ac9fd4f687baaa2bc9a45100625e0/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', 'version': '2.5.5'}, {'bytes': 3051081, 'filename': 'pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'members': 24, 'name': 'PyYAML', 'sha256': '16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426', 'url': 'https://files.pythonhosted.org/packages/04/ab/fceba584a2f90d2a598200c932c94f1c2ce6f01290a0b0a4971097e46004/pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'version': '6.0.5'}, {'bytes': 59983, 'filename': 'donfig-0.8.1.post1-py3-none-any.whl', 'members': 14, 'name': 'donfig', 'sha256': '2a3175ce74a06109ff9307d90a230f81215cbac9a751f4d1c6194644b8204f9d', 'url': 'https://files.pythonhosted.org/packages/0c/d5/c5db1ea3394c6e1732fb3286b3bd878b59507a8f77d32a2cebda7d7b7cd4/donfig-0.8.1.post1-py3-none-any.whl', 'version': '0.8.1.post1'}, {'bytes': 560901, 'filename': 'msgspec-0.23.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'members': 23, 'name': 'msgspec', 'sha256': 'c08f294663135183bd633efd843645687285a445054a876c37506d4e9de7d80b', 'url': 'https://files.pythonhosted.org/packages/59/7a/910a8ff19a5e759f6775eb9efc3b27c509d8c3705f142ab18b9ef3ae0c48/msgspec-0.23.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'version': '0.23.0'}, {'bytes': 1703197, 'filename': 'zarr-3.4.2-py3-none-any.whl', 'members': 106, 'name': 'zarr', 'sha256': 'a21530a931ac3123b4a4aa17146d11eb9ace227733650d5efbebbbfe38053428', 'url': 'https://files.pythonhosted.org/packages/8b/19/56f6907c420c54c7c81a648a266bd047882515fd5182ad432d5e6ca2d545/zarr-3.4.2-py3-none-any.whl', 'version': '3.4.2'}]
HEAD="import zarr as Z\nfrom zarr import zeros as F, open_array as O\nfrom zarr.storage import MemoryStore as S\nfrom zarr.codecs import BytesCodec as B\n"
LINES=['s=S()',"a=F(shape=(3,),dtype='int32',chunks=(2,),store=s,zarr_format=3,codecs=[B(endian='little')])",'print(a[:].tolist())','a[:]=[-2147483648,0,2147483647]','print(a[:].tolist())','print(a.nbytes_stored())','print(a.nchunks_initialized)',"b=O(s,mode='r',zarr_format=3)",'print(b[:].tolist())','a[:]=[0,0,0]','print(b[:].tolist())','print(b.nbytes_stored())','print(b.nchunks_initialized)']
BODY='\n'.join(LINES)+'\n'
R=[]
def edit(i,repl):
 ls=LINES.copy();ls[i]=repl;R.append(('\n'.join(ls)+'\n',i+1))
def rep(i,old,new):
 assert LINES[i].count(old)==1;edit(i,LINES[i].replace(old,new))
edit(0,'s=S(1)');edit(0,"s=S(open('MUST_NOT_EXIST','w'))");edit(0,'s=Z.MemoryStore()');edit(0,'a=S()');R[-1]=(R[-1][0],2)
for x in ["(-1,)","(257,)","(3,1)","(True,)","(3.0,)","3","[3]","(1+2,)"]:rep(1,'shape=(3,)','shape='+x)
for x in ["(0,)","(257,)","(True,)","(2,1)","2","(1+1,)"]:rep(1,'chunks=(2,)','chunks='+x)
for old,new in [("'int32'","'int64'"),("'int32'","'float32'"),("'int32'","'bool'"),("store=s","store='MUST_NOT_EXIST'"),("store=s","store=a"),("zarr_format=3","zarr_format=2"),("zarr_format=3","zarr_format=True"),("codecs=[B(endian='little')]","codecs=[B(endian='big')]"),("codecs=[B(endian='little')]","codecs=[B()]"),("codecs=[B(endian='little')]","codecs=[]"),("codecs=[B(endian='little')]","codecs=[Z.BytesCodec(endian='little')]"),("codecs=[B(endian='little')]","compressor=None"),("codecs=[B(endian='little')]","compressors=None"),("codecs=[B(endian='little')]","codecs=[B(endian='little')],fill_value=0"),("dtype='int32'","dtype='int32',dtype='int32'")]:rep(1,old,new)
edit(1,LINES[1].replace('a=F','s=F'));edit(2,'print(a.tolist())');edit(2,'print(a[0:2].tolist())');edit(2,"print(a[:].tolist(),end='')")
for x in ['a[:]=[1,2]','a[:]=[1,2,3,4]','a[:]=(1,2,3)','a[:]=1','a[:]=[1,2,True]','a[:]=[1,2,2.5]','a[:]=[1,2,2147483648]','a[:]=[1,2,-2147483649]','a[:]=[1,2,1+2]','a[:]=[1,2,-(-3)]','a[0:]=[1,2,3]','a[0]=[1,2,3]','s[:]=[1,2,3]']:edit(3,x)
edit(4,'print(s[:].tolist())');edit(5,'print(a.nbytes)');edit(5,'print(a.nbytes_stored(1))');edit(6,'print(a.nchunks)');edit(6,'print(a.nchunks_initialized())')
for x in ["b=O(s,zarr_format=3,mode='w')","b=O(s,mode='r')","b=O(s,zarr_format=2,mode='r')","a=O(s,zarr_format=3,mode='r')","b=O('MUST_NOT_EXIST',zarr_format=3,mode='r')","b=O(s,zarr_format=3,mode='r',path='')","b=O(store=s,zarr_format=3,mode='r')"]:edit(7,x)
edit(8,'print(a[:].tolist())');edit(9,'b[:]=[0,0,0]');edit(9,'a[:]=[0,0]');edit(10,'print(a[:].tolist())');edit(11,'print(b.nbytes_stored)');edit(12,'print(b.nchunks_initialized())')
R.append(('\n'.join(LINES[:11])+'\n',10))
R.append(('\n'.join(LINES[:8])+'\n',1));R.append((BODY+'print(1)\n',14));R.append((BODY*17,1))
def group(n,c,vals,second=None,module=False):
 ctor='Z.zeros' if module else 'F'; op='Z.open_array' if module else 'O'
 return '\n'.join(['s=S()',f"a={ctor}(chunks=({c},),dtype='int32',zarr_format=3,shape=({n},),codecs=[B(endian='little')],store=s)",'print(a[:].tolist())',f'a[:] = {vals!r}','print(a[:].tolist())','print(a.nbytes_stored())','print(a.nchunks_initialized)',f"b={op}(s,zarr_format=3,mode='r')",'print(b[:].tolist())']+([f'a[:] = {second!r}','print(b[:].tolist())','print(b.nbytes_stored())','print(b.nchunks_initialized)'] if second is not None else []))+'\n'

NATIVE_QA='mod py_rt {#[derive(Clone,Copy)]pub struct Pos; pub fn fail(_:Pos,message:&str)->!{panic!("{}",message)}}\nmod py_zarr {include!(@NATIVE@);}\nuse py_rt::Pos; use py_zarr::*; use std::io::{Read,Write};\nfn get(input:&[u8],i:&mut usize)->u32{let v=u32::from_le_bytes(input[*i..*i+4].try_into().unwrap());*i+=4;v}\nfn put(out:&mut Vec<u8>,n:usize){out.extend_from_slice(&(n as u32).to_le_bytes());}\nfn frame(d:&Entries)->Vec<u8>{let mut o=vec![];for(k,v)in d{put(&mut o,k.len());put(&mut o,v.len());o.extend_from_slice(k.as_bytes());o.extend_from_slice(v);}o}\nfn main(){\n let mut input=vec![];std::io::stdin().read_to_end(&mut input).unwrap();let mut i=0;let count=get(&input,&mut i);let mut out=vec![];let mut cells=0;let mut guards=0;let mut mutations=0;let mut valid_metadata=0;\n std::panic::set_hook(Box::new(|p|{if !p.to_string().contains("read-only mode"){eprintln!("{p}");}}));\n for _ in 0..count{let n=get(&input,&mut i) as usize;let c=get(&input,&mut i) as usize;let vals:Vec<i128>=(0..n).map(|_|get(&input,&mut i) as i32 as i128).collect();cells+=n;\n  let store=MemoryStore::new();let a=store.zeros(n,c,Pos);assert_eq!(a.read_full(Pos),vec![0;n]);assert_eq!(a.chunks_initialized(Pos),0);\n  assert_eq!(a.snapshot(),encode(n,c,&vec![0;n]).unwrap());\n  a.write_full(&vals,Pos);let expected=vals.iter().map(|&x|x as i32).collect::<Vec<_>>();assert_eq!(a.read_full(Pos),expected);\n  let wire=a.snapshot();assert_eq!(wire,encode(n,c,&vals).unwrap());assert_eq!(decode(&wire),Some((n,c,expected.clone())));\n  assert_eq!(a.bytes_stored(Pos),wire.values().map(|v|v.len()).sum::<usize>());assert_eq!(a.chunks_initialized(Pos),wire.len()-1);\n  let view=store.open_read(Pos);assert_eq!(view.read_full(Pos),expected);assert!(std::panic::catch_unwind(std::panic::AssertUnwindSafe(||view.write_full(&vals,Pos))).is_err());guards+=1;\n  let framed=frame(&wire);put(&mut out,n);put(&mut out,c);put(&mut out,framed.len());out.extend_from_slice(&framed);\n  a.write_full(&vec![0;n],Pos);assert_eq!(view.read_full(Pos),vec![0;n]);assert_eq!(view.chunks_initialized(Pos),0);assert_eq!(view.snapshot(),encode(n,c,&vec![0;n]).unwrap());\n }\n assert_eq!(i,input.len());\n for (n,c) in [(0,1),(3,2),(3,3),(256,255)]{let vals:Vec<i128>=(0..n).map(|x|if x%2==0{i32::MIN as i128}else{i32::MAX as i128}).collect();let d=encode(n,c,&vals).unwrap();\n  let reject=|test:Entries|assert!(decode(&test).is_none());\n  for at in 0..d["zarr.json"].len(){let mut x=d.clone();x.get_mut("zarr.json").unwrap()[at]^=1;if (n,c,at)==(0,1,19){/* Independently verified canonical digit mutation: shape 0 to 1, missing chunk is a valid zero-filled cell. */assert_eq!(decode(&x),Some((1,1,vec![0])));assert_eq!(encode(1,1,&[0]).as_ref(),Some(&x));valid_metadata+=1;}else{reject(x);guards+=1;}}\n  let mut x=d.clone();x.remove("zarr.json");reject(x);guards+=1;\n  for k in ["c/-1","c/9999","c/00","c/0/0","other"]{let mut x=d.clone();x.insert(k.to_owned(),vec![]);reject(x);guards+=1;}\n  for(k,raw)in &d{if k=="zarr.json"{continue;}let mut longer=raw.clone();longer.push(0);for v in [vec![],raw[..raw.len()-1].to_vec(),longer,vec![0;raw.len()]]{let mut x=d.clone();x.insert(k.clone(),v);reject(x);guards+=1;}\n   let idx:usize=k[2..].parse().unwrap();let used=c.min(n-idx*c);if used<c{let mut x=d.clone();x.get_mut(k).unwrap()[4*used]=1;reject(x);guards+=1;}\n   for at in 0..(4*used).min(32){let mut x=d.clone();x.get_mut(k).unwrap()[at]^=1;assert_eq!(decode(&x).unwrap().2.len(),n);mutations+=1;}\n  }\n }\n for (n,c,v) in [(257,1,vec![0;257]),(1,0,vec![0]),(1,257,vec![0]),(3,2,vec![1,2]),(0,1,vec![1]),(1,1,vec![i32::MAX as i128+1]),(1,1,vec![i32::MIN as i128-1])]{assert!(encode(n,c,&v).is_none());guards+=1;}\n eprintln!("{count} {cells} {guards} {mutations} {valid_metadata}");std::io::stdout().write_all(&out).unwrap();\n}\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wheel-dir',required=True,type=P.Path);p.add_argument('--rustc',required=True,type=P.Path);a=p.parse_args();wheel_dir=a.wheel_dir.resolve();rustc=a.rustc.resolve();conv=P.Path(__file__).resolve().parents[1]/'py2rust.py';native=conv.parent/'native/zarr.rs'
 with tempfile.TemporaryDirectory(prefix='aor-zarr-') as tmp:
  d=P.Path(tmp);ref=d/'reference';ref.mkdir();seen=set()
  for pin in PINS:
   w=wheel_dir/pin['filename'];assert H(w.read_bytes())==pin['sha256'];count=size=0
   with zipfile.ZipFile(w) as z:
    for m in z.infolist():
     q=P.PurePosixPath(m.filename);assert not q.is_absolute() and '..' not in q.parts and not stat.S_ISLNK(m.external_attr>>16)
     if m.is_dir():continue
     assert m.filename not in seen;seen.add(m.filename);dst=ref/q;dst.parent.mkdir(parents=True,exist_ok=True);data=z.read(m);assert len(data)==m.file_size;dst.write_bytes(data);count+=1;size+=len(data)
   assert (count,size)==(pin['members'],pin['bytes'])
  assert len(seen)==1188
  sys.path.insert(0,str(ref));sys.dont_write_bytecode=True
  import numpy as np,zarr
  from zarr.storage import MemoryStore
  from zarr.codecs import BytesCodec
  from zarr.core.buffer import default_buffer_prototype
  import importlib.metadata as md
  for pin in PINS: assert md.version(pin['name'])==pin['version']
  assert zarr.__version__=='3.4.2' and np.__version__=='2.5.5' and str(ref) in zarr.__file__
  B=default_buffer_prototype().buffer
  def create(n,c,vals):
   s=MemoryStore();a=zarr.zeros(shape=(n,),dtype='int32',chunks=(c,),store=s,zarr_format=3,codecs=[BytesCodec(endian='little')]);assert a[:].tolist()==[0]*n
   a[:]=vals;actual={k:v.to_bytes() for k,v in s._store_dict.items()};assert a[:].tolist()==vals
   b=zarr.open_array(s,mode='r',zarr_format=3);assert b[:].tolist()==vals and b.nchunks_initialized==len(actual)-1 and b.nbytes_stored()==sum(map(len,actual.values()));a[:]=[0]*n;assert b[:].tolist()==[0]*n and b.nchunks_initialized==0
   return actual
  def frame(store):return b''.join(struct.pack('<II',len(k.encode('ascii')),len(v))+k.encode('ascii')+v for k,v in sorted(store.items()))
  def unpack(blob):
   i=0
   while i<len(blob):
    n,c,size=struct.unpack_from('<III',blob,i);i+=12;end=i+size;store={}
    while i<end:
     kl,vl=struct.unpack_from('<II',blob,i);i+=8;k=blob[i:i+kl].decode('ascii');i+=kl;store[k]=blob[i:i+vl];i+=vl
    assert i==end;yield n,c,store
  I32_MIN,I32_MAX=-2**31,2**31-1
  rng=random.Random(268_342)
  digest=hashlib.sha256();cases=rows=stored_chunks=stored_bytes=padding=nonzero=0;dims=set();chunk_sizes=set();seen_min=seen_max=seen_zero=zero_chunks=0
  # Every shape length and chunk length, variable boundary sizes, dense/sparse/zero
  # chunks, both i32 extremes. 3 fixed combinations for every shape.
  fixtures=[]
  for n in range(257):
   for c in [max(1,n), (n%256)+1, max(1,min(256,n//3+1))]:
    vals=[]
    for i in range(n):
     t=(i+n+c)%17
     x=0 if t<7 else I32_MIN if t==7 else I32_MAX if t==8 else rng.randint(I32_MIN,I32_MAX)
     if (i//c+n)%7==0:x=0
     vals.append(x)
    fixtures.append((n,c,vals))
  for n,c in [(0,256),(1,256),(3,1),(3,2),(3,3),(3,4),(256,1),(256,2),(256,255)]:
   for vals in [[0]*n,[I32_MIN if i%2 else I32_MAX for i in range(n)]]:fixtures.append((n,c,vals))
  for _ in range(128):
   n=rng.randrange(257);c=rng.randrange(1,257);fixtures.append((n,c,[rng.choice([0,0,I32_MIN,I32_MAX,rng.randint(I32_MIN,I32_MAX)]) for _ in range(n)]))
  expected=bytearray();inp=bytearray(struct.pack('<I',len(fixtures)))
  for n,c,vals in fixtures:
   raw=frame(create(n,c,vals));expected.extend(struct.pack('<III',n,c,len(raw)));expected.extend(raw);inp.extend(struct.pack('<II',n,c));inp.extend(struct.pack('<'+'i'*n,*vals))
  assert H(expected)=='441c7d71291c841780ee01a8bd918b4920ce4e2c1adf8492bdbbcf95f6058756'
  def run(argv,**kw):return subprocess.run([str(x) for x in argv],cwd=d,capture_output=True,timeout=240,**kw)
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'};native_src=d/'native.rs';native_src.write_text(NATIVE_QA.replace('@NATIVE@',json.dumps(str(native))))
  direct=[];reopens=0
  for opt in [[],['-O']]:
   exe=d/'native';r=run([rustc,'--edition=2021',*opt,native_src,'-o',exe]);assert r.returncode==0,r.stderr
   r=run([exe],input=bytes(inp),env=env);assert r.returncode==0 and r.stdout==expected,r.stderr;direct.append(r.stderr.decode().strip())
   # Only actual byte-identical valid maps go to external pinned Zarr parser.
   for (n,c,store),(rn,rc,vals) in zip(unpack(r.stdout),fixtures,strict=True):
    assert (n,c)==(rn,rc);b=zarr.open_array(MemoryStore({k:B.from_bytes(v) for k,v in store.items()}),mode='r',zarr_format=3);assert b.shape==(n,) and b.chunks==(c,) and str(b.dtype)=='int32' and b[:].tolist()==vals;reopens+=1
  assert direct[0]==direct[1]=='917 118332 2969 60 1',direct
  src=d/'input.py';out=d/'out.rs';exe=d/'program';dig=hashlib.sha256();stats=dict(cases=0,actual_bins=0,bytes=0,atomic=0,unused=0,direct_receipts=direct,actual_native_reopens=reopens,direct_fixture_sha256=H(expected));samples=[(0,1,[]),(1,256,[I32_MIN]),(3,1,[I32_MAX,0,I32_MIN]),(3,2,[-1,0,1]),(256,255,list(range(256)))]+fixtures[::31]
  pieces=[group(n,c,v,[0]*n if k%2 else [I32_MAX]*n,k%2==1) for k,(n,c,v) in enumerate(samples)];scripts=[HEAD+''.join(pieces[i:i+6]) for i in range(0,len(pieces),6)]+[HEAD+group(3,2,[I32_MIN,0,I32_MAX],[0,0,0])*16]
  for body in scripts:
   src.write_text(body);r=run([sys.executable,'-S','-c',f'import sys;sys.path.insert(0,{str(ref)!r});exec(compile(open({str(src)!r}).read(),{str(src)!r},"exec"))']);assert r.returncode==0 and not r.stderr,r.stderr;want=r.stdout
   r=run([sys.executable,conv,src,'-o',out]);assert r.returncode==0 and b'mod py_zarr' in out.read_bytes() and b'py_zarr::MemoryStore::new' in out.read_bytes(),r.stderr
   for opt in [[],['-O']]:
    r=run([rustc,'--edition=2021',*opt,out,'-o',exe]);assert r.returncode==0,r.stderr;r=run([exe],env=env);assert r.returncode==0 and not r.stderr and r.stdout==want,(r.stdout,want,r.stderr);dig.update(r.stdout);stats['actual_bins']+=1;stats['bytes']+=len(r.stdout)
  stats['cases']=len(pieces)+16
  for body,line in R:
   src.write_text(HEAD+body)
   for mode in ('stdout','fresh','existing'):
    out.unlink(missing_ok=True)
    if mode=='existing':out.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',out])]);assert r.returncode!=0 and not r.stdout and f':{line+HEAD.count(chr(10))}:'.encode() in r.stderr,(body,r.stderr)
    assert (out.read_bytes()==b'old\x00' if mode=='existing' else not out.exists()) and not (d/'MUST_NOT_EXIST').exists();stats['atomic']+=1
  src.write_text('print(1)\n');a1=run([sys.executable,conv,src]);src.write_text(HEAD+'print(1)\n');a2=run([sys.executable,conv,src]);assert a1.returncode==a2.returncode==0 and a1.stdout==a2.stdout and b'mod py_zarr' not in a2.stdout;stats['unused']=1
  print(json.dumps({**stats,'source_stdout_sha256':dig.hexdigest()}))
if __name__=='__main__':main()
