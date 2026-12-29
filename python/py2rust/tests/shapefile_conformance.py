"""Actual pyshp3.2.0 pinned reference vs bounded native POINT reader."""
import argparse,hashlib,io,pathlib as P,random,stat,struct,subprocess as sp,sys,tempfile,zipfile,math
SHA='c7c1c67d04d25533e6a09c014c805a4f012df0ad1b78fb08aa7b8a2612a7ae26'
NAME='pyshp-3.2.0-py3-none-any.whl'
def wire(sf,values):
 a,b,c=[io.BytesIO() for _ in range(3)]
 w=sf.Writer(shp=a,shx=b,dbf=c,shapeType=sf.POINT,encoding='utf-8');w.field('id','N',size=4,decimal=0)
 for i,(x,y) in enumerate(values):w.point(x,y);w.record(i)
 w.close()
 d=c.getvalue();d=d[:1]+bytes([126,1,1])+d[4:]
 return a.getvalue(),b.getvalue(),d
def projection(sf,buffers):
 a,b,c=map(io.BytesIO,buffers);r=sf.Reader(shp=a,shx=b,dbf=c,encoding='utf-8',strict=True);s=r.shapes()
 assert r.shapeType==1 and len(s)==len(r.records()) and all(x.shapeType==1 and len(x.points)==1 for x in s)
 assert [r[0] for r in r.records()]==list(range(len(s)))
 return [x.points[0] for x in s]
def bits(x):return struct.pack('<d',x)
def body(buffers,alias=False):
 if alias:head="import shapefile as SF\nimport io as I\n";reader="SF.Reader";bio="I.BytesIO"
 else:head="from shapefile import Reader\nfrom io import BytesIO\n";reader="Reader";bio="BytesIO"
 return head+''.join(f'{n} = {b!r}\n' for n,b in zip(('shp','shx','dbf'),buffers))+f"s = {reader}(shp={bio}(shp), shx={bio}(shx), dbf={bio}(dbf), encoding='utf-8', strict=True).shapes()\n"
def run(args,cwd,timeout=60,env=None):
 return sp.run(list(map(str,args)),cwd=cwd,timeout=timeout,env=env,capture_output=True)
def require(r):assert r.returncode==0 and not r.stderr,(r.returncode,r.stdout[-1000:],r.stderr[-2000:])
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--wheel-dir',required=True,type=P.Path);ap.add_argument('--rustc',required=True,type=P.Path);a=ap.parse_args()
 stage=P.Path(__file__).resolve().parents[1];converter=stage/'py2rust.py';rustc=a.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-pyshp-') as tmp:
  d=P.Path(tmp);ref=d/'reference';w=a.wheel_dir.resolve()/NAME;bb=w.read_bytes();assert len(bb)==81283 and hashlib.sha256(bb).hexdigest()==SHA
  seen=set()
  with zipfile.ZipFile(w) as z:
   for item in z.infolist():
    v=P.PurePosixPath(item.filename);assert not v.is_absolute() and '..' not in v.parts and not stat.S_ISLNK(item.external_attr>>16)
    if not item.is_dir():assert item.filename not in seen;seen.add(item.filename)
   z.extractall(ref)
   assert len(seen)==5 and sum((ref/x).stat().st_size for x in seen)==301844 and all((ref/x).read_bytes()==z.read(x) for x in seen)
  sys.path.insert(0,str(ref));import shapefile as sf
  assert sf.__version__=='3.2.0' and P.Path(sf.__file__).is_relative_to(ref)
  rng=random.Random(2773);sets=[[],[(0.,-0.)],[(1.25,-2.5),(-0.,4.)],[(1e-320,-1e-320),(1e6,-1e6)]]
  for n in range(65):
   sets.append([(rng.uniform(-1e6,1e6),rng.uniform(-1e6,1e6)) for _ in range(n)])
  # Extra boundary/null-free genuine shapefiles, each reopened via actual pinned package.
  for _ in range(128):sets.append([(rng.choice([0.,-0.,1e-320,-1e-320,1e6,-1e6,rng.uniform(-1e6,1e6)]),rng.uniform(-1e6,1e6)) for _ in range(rng.randrange(65))])
  wires=[];oracle=[];data=bytearray()
  def field(x):return struct.pack('<I',len(x))+x
  for vals in sets:
   buffers=wire(sf,vals);got=projection(sf,buffers);assert [[bits(x) for x in p] for p in got]==[[bits(x) for x in p] for p in vals]
   expected=b''.join(bits(x) for p in got for x in p);wires.append(buffers);oracle.append(expected);data+=b'\x01'+b''.join(field(x) for x in (*buffers,expected))
  bad=[];sample=wires[3]
  # Mutations are targeted at fields that are categorically invalid for the documented profile.
  for k,b in enumerate(sample):
   for j in range(len(b)):
    q=list(sample);q[k]=b[:j];bad.append(q)
   for suffix in (b'\x00',b'\x01\x02'):
    q=list(sample);q[k]=b+suffix;bad.append(q)
  for k,offset in [(0,0),(0,4),(0,27),(0,28),(0,32),(0,36),(0,68),(0,103),(0,107),(0,108),(1,0),(1,25),(1,32),(1,68),(1,103),(1,107),(2,0),(2,2),(2,3),(2,4),(2,8),(2,10),(2,12),(2,32),(2,43),(2,48),(2,49),(2,64),(2,65),(2,69),(2,len(sample[2])-1)]:
   q=list(sample);b=bytearray(q[k]);b[offset]=255;q[k]=bytes(b);bad.append(q)
  # Coordinates beyond range, NaN and infinity are unsupported; alter record value.
  for x in (1000001.,float('nan'),float('inf')):
   q=list(sample);b=bytearray(q[0]);b[112:120]=bits(x);q[0]=bytes(b);bad.append(q)
  for q in bad:data+=b'\x00'+b''.join(field(x) for x in (*q,b''))
  (d/'fixtures.bin').write_bytes(data)
  harness='''mod py_rt {#[derive(Clone,Copy)]pub struct Pos; pub fn fail(_:Pos,msg:&str)->!{panic!("{}",msg)}}\nmod parser {include!('''+str(stage/'native/shapefile.rs').replace('\\','\\\\').__repr__().replace("'",'"')+''');}
fn field<'a>(rest:&mut &'a [u8])->&'a [u8]{let n=u32::from_le_bytes(rest[..4].try_into().unwrap())as usize;let(a,b)=rest[4..].split_at(n);*rest=b;a}
fn main(){let b=std::fs::read("fixtures.bin").unwrap();let mut r=b.as_slice();let(mut good,mut bad)=(0,0);
while !r.is_empty(){let valid=r[0];r=&r[1..];let a=field(&mut r);let b=field(&mut r);let c=field(&mut r);let e=field(&mut r);
let got=parser::parse(a,b,c);if valid==0{assert!(got.is_none());bad+=1}else{let v=got.unwrap();let actual:Vec<u8>=v.iter().flat_map(|p|p.iter().flat_map(|x|x.to_bits().to_le_bytes())).collect();assert_eq!(actual,e);good+=1;}}
println!("{} {}",good,bad);}
'''
  (d/'check.rs').write_text(harness);digest=hashlib.sha256()
  for opt in ([],['-O']):
   exe=d/'direct';require(run([rustc,'--edition=2021','-Awarnings',*opt,d/'check.rs','-o',exe],d));q=run([exe],d,env={'PATH':''});require(q);assert q.stdout==f'{len(wires)} {len(bad)}\n'.encode();digest.update(q.stdout)
  blocks=0;compiled=0;projected=0
  for i in [0,1,2,3,4,5,8,12,16,24,32,48,68]:
   buffers=wires[i];points=projection(sf,buffers);s=body(buffers,bool(i%2))+"print(len(s))\n";expect=[str(len(points))]
   for j,p in enumerate(points):
    for k in (0,1):s+=f"print(s[{j}].points[0][{k}])\n";expect.append(repr(p[k]))
    s+=f"print(s[{j-len(points)}].shapeType)\n";expect.append('1')
   src=d/'fixture.py';src.write_text(s);rs=d/'native.rs';require(run([sys.executable,'-I',converter,src,'-o',rs],d));assert b'mod py_shapefile' in rs.read_bytes()
   for opt in ([],['-O']):
    exe=d/'native';require(run([rustc,'--edition=2021','-Awarnings',*opt,rs,'-o',exe],d));q=run([exe],d,env={'PATH':''});require(q)
    lines=q.stdout.decode().splitlines();assert len(lines)==len(expect) and lines[0]==expect[0]
    for j in range(len(points)):
     for k in (0,1):assert bits(float(lines[1+3*j+k]))==bits(float(expect[1+3*j+k]))
     assert lines[3+3*j]=='1'
    projected+=2*len(points);compiled+=1;digest.update(q.stdout)
   blocks+=1
  # Runtime subset rejection for literal malformed file passed to otherwise supported reader.
  for buffers in [bad[0],bad[-1],bad[-5]]:
   src=d/'bad.py';src.write_text(body(buffers)+"print(len(s))\n");rs=d/'bad.rs';require(run([sys.executable,'-I',converter,src,'-o',rs],d));exe=d/'bad';require(run([rustc,'--edition=2021','-Awarnings',rs,'-o',exe],d));p=run([exe],d,env={'PATH':''});assert p.returncode!=0 and not p.stdout and b'invalid or unsupported canonical POINT' in p.stderr
  valid=body(wires[2])+"print(len(s))\n"
  negatives=[
   valid.replace('strict=True','strict=False'), valid.replace("encoding='utf-8'","encoding='latin-1'"),valid.replace('.shapes()','.shapes(bbox=[0,0,1,1])'),
   valid.replace('Reader(shp=',"Reader('MUST_NOT_EXIST',shp="), valid.replace('BytesIO(shp)','open("MUST_NOT_EXIST","wb")'),
   valid.replace('BytesIO(shp)','BytesIO(bytes(shp))'),valid.replace('BytesIO(shp)','BytesIO(b"X"*2)'),valid.replace('print(len(s))','print(s)'),
   valid.replace('print(len(s))','print(s[0].points)'),valid.replace('print(len(s))','print(s[0].points[1][0])'),
   valid.replace('print(len(s))','print(s[0].points[0][2])'),valid.replace('print(len(s))','print(s[True].shapeType)'),
   valid.replace('print(len(s))','print(s[0].bbox)'),valid.replace('print(len(s))','s[0].points[0][0] = 4'),
   valid.replace('print(len(s))','x=s\nprint(len(x))'),valid.replace('print(len(s))','print(len(s), len(s))'),
   valid.replace('print(len(s))','print(len(s), end="")'),valid.replace('print(len(s))','print(len(s))\nopen("MUST_NOT_EXIST","w")'),
   "from shapefile import Reader\nr=Reader('MUST_NOT_EXIST')\nprint(len(r.shapes()))\n",
   "from shapefile import Writer\nprint(Writer('MUST_NOT_EXIST'))\n",
  ]
  for s in negatives:
   src=d/'bad.py';src.write_text(s);rs=d/'reject.rs'
   if rs.exists():rs.unlink()
   q=run([sys.executable,'-I',converter,src,'-o',rs],d);assert q.returncode!=0 and not rs.exists() and not (d/'MUST_NOT_EXIST').exists(),(s,q.stdout,q.stderr)
   q=run([sys.executable,'-I',converter,src],d);assert q.returncode!=0 and not q.stdout and not (d/'MUST_NOT_EXIST').exists()
   rs.write_bytes(b'keep');q=run([sys.executable,'-I',converter,src,'-o',rs],d);assert q.returncode!=0 and rs.read_bytes()==b'keep' and not (d/'MUST_NOT_EXIST').exists()
  print(f'PASS {len(seen)} wheel members, {len(wires)} native files per mode, {sum(map(len,sets))} points/mode, {len(bad)} malformed guards/mode, {blocks} source blocks {compiled} Rust binaries {projected} scalar projections, {len(negatives)*3} atomics, digest {digest.hexdigest()}')
if __name__=='__main__':main()
