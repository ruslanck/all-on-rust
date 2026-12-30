"""Pinned native single synchronous Local context; no runtime Python or concurrency."""
import argparse,hashlib,json,pathlib,random,stat,subprocess,sys,tempfile,zipfile
PIN='45b323f140cf35211151344b25541a7221a54ac103353dff0eb9ef3a70817bf9'
WHEEL='asgiref-3.14.0-py3-none-any.whl'
HEAD='from asgiref.local import Local\na=Local()\na.x=1\nb=a\nb.x="ok"\nc=Local(thread_critical=True)\nc.x=False\n'
SAMPLE=HEAD+'print(a.x,b.x,c.x)\n'
EXPECTED=b'ok ok False\n'
BAD=[
 SAMPLE+'print(a.missing)\n', SAMPLE+'print(c.missing)\n', SAMPLE+'print(a)\n', SAMPLE+'print(a.x, b)\n', SAMPLE+'print(a.x,end="")\n',
 SAMPLE+'del a.x\n', SAMPLE+'a.x+=1\n', SAMPLE+'a.x=a.x\n', SAMPLE+'setattr(a,"x",1)\n', SAMPLE+'getattr(a,"x")\n',
 SAMPLE+'a.x=[]\n', SAMPLE+'a.x={}\n', SAMPLE+'a.x=1.5\n', SAMPLE+'a.x=b"bytes"\n', SAMPLE+'a.x=3j\n', SAMPLE+'a.x=1+2\n', SAMPLE+'a.x=+-1\n',
 SAMPLE+'a.x=170141183460469231731687303715884105728\n', SAMPLE+'a.x=-170141183460469231731687303715884105729\n',
 SAMPLE+'a.x="\\ud800"\n', SAMPLE+'a.x='+repr('a'*4097)+'\n', SAMPLE+'a.x='+repr('🤖'*1025)+'\n',
 SAMPLE+'a._storage="bad"\n', SAMPLE+'a.__dict__=None\n', SAMPLE+'a.'+'x'*65+'=1\n', SAMPLE+'a.é=1\n',
 SAMPLE+'a.x=1\nb.unknown=2\nprint(c.unknown)\n', SAMPLE+'a=Local()\nprint(a.x)\n', SAMPLE+'a=c\nprint(a.missing)\n',
 SAMPLE.replace('Local()','Local(1)'), SAMPLE.replace('Local()','Local(None)'), SAMPLE.replace('Local()','Local(thread_critical="true")'),
 SAMPLE.replace('Local()','Local(True,False)'), SAMPLE.replace('Local()','Local(False,thread_critical=True)'), SAMPLE.replace('Local()','Local(unknown=True)'),
 SAMPLE.replace('from asgiref.local import Local','from asgiref import Local'), SAMPLE.replace('from asgiref.local import Local','from asgiref.local import *'),
 SAMPLE.replace('from asgiref.local import Local','from asgiref.local import Local as print'), SAMPLE.replace('from asgiref.local import Local','from asgiref.local import Local, _CVar'),
 SAMPLE.replace('from asgiref.local import Local','import asyncio\nfrom asgiref.local import Local'), SAMPLE+'open("MUST_NOT_EXIST","w")\n',
 SAMPLE+'print(a.x,a.x,a.x,a.x,a.x,a.x,a.x,a.x,a.x)\n', SAMPLE+'print(a.x)\n'*64,
 SAMPLE+''.join(f'a.field{i}=1\n' for i in range(32)), SAMPLE+''.join(f'o{i}=Local()\n' for i in range(7)),
 SAMPLE+''.join(f'alias{i}=a\n' for i in range(30)), SAMPLE+'a="bad"\n', SAMPLE+'a.x: int=2\n',
 HEAD,'from asgiref.local import Local\nLocal()\n','import asgiref\nprint(asgiref)\n','from asgiref.local import Local\na=Local()\nprint(a.x)\n',
]

def sha(x):return hashlib.sha256(x).hexdigest()
def run(cmd,cwd=None,env=None):return subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=120)

def scalar(r):
 fixed=[None,True,False,0,1,-1,-(1<<127),(1<<127)-1,'','a','é','🤖','\x00\r\n\t','\'"\\','None','True','\U0010ffff','\u200d']
 if r.randrange(4):return r.choice(fixed)
 if r.randrange(2):return r.randrange(-(1<<127),1<<127)
 return ''.join(r.choices(['a','é','汉','ё','🤖','\x00','\t','\r','\n','\u2028','\u200d','\'','"','\\','\x7f','\U0010ffff'],k=r.randrange(300)))

def workflows():
 yield SAMPLE
 yield SAMPLE.replace('import Local','import Local as Context').replace('Local(','Context(').replace('thread_critical=True','False')
 yield SAMPLE+'a=c\na.x=123\nprint(b.x,c.x,a.x)\nb=Local(True)\nb.x=None\nprint(a.x,c.x,b.x)\n'
 yield ('from asgiref.local import Local\na=Local()\n'+''.join(f'a.f{i}={i}\n' for i in range(32))
        +''.join('print('+','.join(f'a.f{j}' for j in range(i,i+8))+')\n' for i in range(0,32,8)))
 yield 'from asgiref.local import Local\na=Local()\na.'+'z'*64+'=1\nprint(a.'+'z'*64+')\n'
 rng=random.Random(297)
 for n in range(1,9):
  src='from asgiref.local import Local\n'
  for i in range(n):src+=f'a{i}=Local(thread_critical={bool(i%2)!r})\na{i}.value={scalar(rng)!r}\nb{i}=a{i}\nb{i}.value={scalar(rng)!r}\n'
  for i in range(n):src+=f'print(a{i}.value,b{i}.value)\n'
  for i in range(n-1):src+=f'a{i}=b{i+1}\nprint(a{i}.value,b{i+1}.value)\n'
  for i in range(n):src+=f'b{i}.value={scalar(rng)!r}\nprint(b{i}.value)\n'
  yield src
 for text in ['x'*4096,'é'*2048,'🤖'*1024,'a\x00\r\n\t']:
  yield SAMPLE.replace('b.x="ok"','b.x='+repr(text))

def encode(x):
 if x is None:return b'\x00'
 if type(x) is bool:return b'\x01'+bytes([x])
 if type(x) is int:return b'\x02'+x.to_bytes(16,'big',signed=True)
 b=x.encode();return b'\x03'+len(b).to_bytes(4,'big')+b

def projection(x):
 tag={type(None):'N',bool:'B',int:'I',str:'S'}[type(x)]
 return (tag+':'+str(x)+'\n').encode()

DIRECT='''mod py_rt {pub type Pos=(usize,usize); pub fn fail(_p:Pos,m:&str)->! {eprintln!("{}",m);std::process::exit(1)}}
mod py_asgiref {include!("ASGIREF");}
use py_asgiref::*;
fn parse(data:&mut &[u8])->LocalValue{
 let tag=data[0];*data=&data[1..];match tag {
  0=>LocalValue::None,1=>{let b=data[0]!=0;*data=&data[1..];LocalValue::Bool(b)},
  2=>{let n=i128::from_be_bytes(data[..16].try_into().unwrap());*data=&data[16..];LocalValue::Int(n)},
  3=>{let n=u32::from_be_bytes(data[..4].try_into().unwrap()) as usize;let s=std::str::from_utf8(&data[4..4+n]).unwrap().to_owned();*data=&data[4+n..];LocalValue::Str(s)},_=>panic!(),
 }
}
fn emit(x:LocalValue){let t=match &x {LocalValue::None=>"N",LocalValue::Bool(_)=>"B",LocalValue::Int(_)=>"I",LocalValue::Str(_)=>"S"};println!("{}:{}",t,x.text());}
fn main(){
 let args:Vec<_>=std::env::args().collect();let p=(1,1);
 if args.len()>1 {let a=Local::new(false);match args[1].as_str(){
  "field"=>a.put("_bad",LocalValue::None,p),
  "length"=>a.put(&"x".repeat(65),LocalValue::None,p),
  "string"=>a.put("x",LocalValue::Str("a".repeat(4097)),p),
  "count"=>{for i in 0..33 {a.put(&format!("k{}",i),LocalValue::None,p);}},
  "missing"=>{let _=a.get("x",p);}, _=>panic!()};return;}
 let mut data=include_bytes!("DATA").as_slice();
 while !data.is_empty(){let flags=data[0];let n=data[1] as usize;data=&data[2..];
  let a=Local::new(flags&1!=0);let b=Local::new(flags&2!=0);let alias=a.clone();
  for i in 0..n {let k=format!("f{}",i);let x=parse(&mut data);let y=parse(&mut data);let z=parse(&mut data);
   a.put(&k,x,p);b.put(&k,y,p);alias.put(&k,z,p);
   emit(a.get(&k,p));emit(alias.get(&k,p));emit(b.get(&k,p));
  }
  for i in (0..n).rev(){let k=format!("f{}",i);emit(a.get(&k,p));emit(b.get(&k,p));}
 }
}
'''

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--wheel-dir',required=True,type=pathlib.Path);parser.add_argument('--rustc',required=True,type=pathlib.Path);args=parser.parse_args()
 converter=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=args.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-asgiref-') as name:
  d=pathlib.Path(name);ref=d/'reference';ref.mkdir();members=0
  f=args.wheel_dir/WHEEL;assert sha(f.read_bytes())==PIN
  with zipfile.ZipFile(f) as z:
   assert not z.testzip()
   for m in z.infolist():
    assert not pathlib.PurePosixPath(m.filename).is_absolute() and '..' not in pathlib.PurePosixPath(m.filename).parts
    if m.is_dir():continue
    assert not stat.S_ISLNK(m.external_attr>>16)
    t=ref/m.filename;assert not t.exists();t.parent.mkdir(parents=True,exist_ok=True);data=z.read(m);t.write_bytes(data);assert t.read_bytes()==data;members+=1
  assert members==16
  sys.path.insert(0,str(ref))
  from asgiref.local import Local
  from importlib.metadata import version
  assert version('asgiref')=='3.14.0' and str(ref) in sys.modules['asgiref.local'].__file__
  rng=random.Random(297001);payload=bytearray();expected=bytearray();cases=0;cells=0
  for n in list(range(33))*8+[rng.randint(0,32) for i in range(250)]:
   flags=cases%4;cases+=1;payload+=bytes([flags,n]);a=Local(bool(flags&1));b=Local(bool(flags&2));alias=a
   for i in range(n):
    k=f'f{i}';x,y,z=(scalar(rng) for _ in range(3));payload+=encode(x)+encode(y)+encode(z)
    setattr(a,k,x);setattr(b,k,y);setattr(alias,k,z)
    expected+=projection(getattr(a,k))+projection(getattr(alias,k))+projection(getattr(b,k));cells+=3
   for i in reversed(range(n)):
    k=f'f{i}';expected+=projection(getattr(a,k))+projection(getattr(b,k));cells+=2
  data=d/'payload.bin';data.write_bytes(payload)
  direct=d/'direct.rs';direct.write_text(DIRECT.replace('"ASGIREF"',json.dumps(str(converter.parent/'native/asgiref.rs'))).replace('"DATA"',json.dumps(str(data))))
  binary=d/'binary';env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  guards={'field':'ValueError: Local field requires a public ASCII name of 1..64 bytes','length':'ValueError: Local field requires a public ASCII name of 1..64 bytes','string':'ValueError: Local string exceeds 4096 UTF-8 bytes','count':'ValueError: Local allows at most 32 fields per instance','missing':'ValueError: Local read requires a previously assigned field in this context'}
  for flags in ([],['-O']):
   comp=run([rustc,'--edition=2021','-Awarnings',*flags,direct,'-o',binary],d);assert comp.returncode==0,comp.stderr
   got=run([binary],d,env);assert got.returncode==0 and not got.stderr and got.stdout==expected,(got.stderr,got.stdout[:100])
   for k,v in guards.items():
    g=run([binary,k],d,env);assert g.returncode==1 and not g.stdout and g.stderr==v.encode()+b'\n',g
  print(f'{cases} native workflows/mode, {cells} typed projections, {len(expected)} bytes SHA256 {sha(expected)}, {len(guards)} guards/mode, {members} pinned members',flush=True)
  p=d/'case.py';rs=d/'case.rs';out=bytearray();count=0
  launcher='import sys,runpy;sys.path.insert(0,sys.argv[1]);import asgiref.local;from importlib.metadata import version;assert version("asgiref")=="3.14.0" and asgiref.local.__file__.startswith(sys.argv[1]+"/");runpy.run_path(sys.argv[2],run_name="__main__")'
  for src in workflows():
   p.write_text(src);got=run([sys.executable,'-I','-S','-c',launcher,ref,p],d);assert got.returncode==0 and not got.stderr,got.stderr
   out+=got.stdout;count+=1
   conv=run([sys.executable,'-I',converter,p,'-o',rs],d);assert conv.returncode==0,(src[:300],conv.stderr)
   generated=rs.read_bytes();assert b'mod py_asgiref' in generated and b'.put(' in generated and b'.get(' in generated
   for flags in ([],['-O']):
    comp=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',binary],d);assert comp.returncode==0,comp.stderr
    actual=run([binary],d,env);assert actual.returncode==0 and not actual.stderr and actual.stdout==got.stdout,(actual.stderr,actual.stdout[:200],got.stdout[:200])
  print(f'{count} source workflows/{count*2} actual Rust binaries; {len(out)} stdout bytes SHA256 {sha(out)}',flush=True)
  for src in BAD:
   p.write_text(src)
   for mode in ('stdout','fresh','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    cmd=[sys.executable,'-I',converter,p]+([] if mode=='stdout' else ['-o',rs]);q=run(cmd,d)
    assert q.returncode!=0 and not q.stdout and not (d/'MUST_NOT_EXIST').exists(),(src[:200],mode,q)
    if mode=='old':assert rs.read_bytes()==b'// keep\n'
    else:assert not rs.exists()
  print(f'{len(BAD)*3} atomic rejects',flush=True)
  p.write_text('print(1)\n');a=run([sys.executable,'-I',converter,p],d)
  for imp in ('from asgiref.local import Local','from asgiref.local import Local as L'):
   p.write_text(imp+'\nprint(1)\n');b=run([sys.executable,'-I',converter,p],d);assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_asgiref' not in b.stdout
  print('2 inert imports',flush=True)
if __name__=='__main__':main()
