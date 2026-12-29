HEAD='from rasterio.transform import from_origin as F\n'
BASE='from rasterio.transform import from_origin as F\nt=F(100,200,2,3)\n'
POSITIVE='import rasterio\nimport rasterio.transform as Tr\nfrom rasterio import transform as R\nfrom rasterio.transform import from_origin as F\nt=F(100,200,2,3)\nu=t\nt=Tr.from_origin(-0.0,0,-0.0,0.0)\nprint(u.a,u.b,u.c,u.d,u.e,u.f)\nprint(t.a,t.b,t.c,t.d,t.e,t.f)\nx,y=u@(4,5)\nprint(x,y)\nx,y=Tr.from_origin(-1,-2,3,4)*[2,3]\nprint(x,y)\nx,y=R.from_origin(-1,-2,-3,-4)@(2,3)\nprint(x,y)\nprint(rasterio.transform.from_origin(1,2,-3,-4).a,F(1,2,3,4).e)\n'
EXPECTED=[[2.0, 0.0, 100.0, 0.0, -3.0, 200.0], [0.0, 0.0, 0.0, 0.0, 0.0, 0.0], [108.0, 185.0], [5.0, -14.0], [-7.0, 10.0], [-3.0, -4.0]]
CASES=[('from rasterio.transform import from_origin as F\n', 'print(F(1,2,3))', 2), ('from rasterio import from_origin\n', 'print(1)', 1), ('import rasterio\n', 'print(rasterio.from_origin(1,2,3,4).a)', 2), ('import rasterio\n', "print(rasterio.open('MUST_NOT_EXIST'))", 2), ('import rasterio.transform as T\n', 'print(T.from_bounds(1,2,3,4,5,6))', 2), ('import rasterio.io\n', 'print(1)', 1), ('from rasterio.transform import Affine\n', 'print(1)', 1), ('from rasterio.transform import from_origin as print\n', 'print(1)', 1), ('from rasterio.transform import from_origin as _F\n', 'print(1)', 1), ('from rasterio.transform import from_origin as ฟ\n', 'print(1)', 1), ('from rasterio.transform import from_origin as F\n', 'print(F(1,2,3,4,5).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(west=1,north=2,xsize=3,ysize=4).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(True,2,3,4).a)', 2), ('from rasterio.transform import from_origin as F\n', "print(F('1',2,3,4).a)", 2), ('from rasterio.transform import from_origin as F\n', 'print(F(1e309,2,3,4).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(-1000001,2,3,4).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(1,2,3,1e9).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(1+2,2,3,4).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(- -1,2,3,4).a)', 2), ('from rasterio.transform import from_origin as F\n', 'print(F(*(1,2,3,4)).a)', 2), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t[0])', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t.g)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t.to_gdal())', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t.a())', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(bool(t))', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t==t)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t is t)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(len(t))', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nt.a=9', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nt[0]=9', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t@(1,2))', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\np=t@(1,2)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nx,x=t@(1,2)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nx,y=t@(1,2,3)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nx,y=t@(False,2)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nx,y=t@(1000001,2)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nx,y=t+ (1,2)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nx,y=t*(1,2,3)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nlen,y=t@(1,2)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(t*t)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint(~t)', 3), ('from rasterio.transform import from_origin as F\n', 't=F(1,2,3,4)\nprint((1,2)*t)', 3), ('from rasterio.transform import from_origin as F\n', '_t=F(1,2,3,4)', 2), ('from rasterio.transform import from_origin as F\n', 'len=F(1,2,3,4)', 2), ('from rasterio.transform import from_origin as F\n', '__name__=F(1,2,3,4)', 2), ('from rasterio.transform import from_origin as F\n', 'def fn()->float:\n    return F(1,2,3,4).a', 3), ('from rasterio.transform import from_origin as F\n', 'x=1\nprint(F(x,2,3,4).a)', 3), ('from rasterio.transform import from_origin as F\n', "print(F(open('MUST_NOT_EXIST','w'),2,3,4).a)", 2)]
"""Actual pinned Rasterio versus native Rust pure from_origin limited subset."""
import argparse,hashlib,io,itertools,json,math,os,pathlib,random,re,stat,struct,subprocess,sys,tempfile,zipfile
PINS=[('rasterio', '1.5.2', 'rasterio-1.5.2-cp312-cp312-manylinux_2_28_x86_64.whl', '8d0f9c1ba8975fe2980bbef313310982eeea0558f8c8f4989aed5fc6fbeac5c0', 39205905, 256), ('affine', '3.0.1', 'affine-3.0.1-py3-none-any.whl', 'cda3b303325e7bf2bf34817e68753a0d1c4cacbdd451fe67c4878dc2ecbaa540', 10887, 7), ('attrs', '26.1.0', 'attrs-26.1.0-py3-none-any.whl', 'c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309', 67548, 35), ('certifi', '2026.11.20', 'certifi-2026.11.20-py3-none-any.whl', '7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f', 127913, 12), ('click', '8.5.1', 'click-8.5.1-py3-none-any.whl', '8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37', 126163, 22), ('numpy', '2.5.5', 'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507', 15720599, 924), ('pyparsing', '3.3.4', 'pyparsing-3.3.4-py3-none-any.whl', '908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac', 124815, 23)]
P=pathlib.Path
def run(args,cwd,env=None,timeout=120,input=None):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=timeout,input=input)
def ok(x):assert x.returncode==0 and not x.stderr,(x.returncode,x.stdout,x.stderr)
def unpack_wheels(wheels,reference):
 count=0
 for _,_,name,sha,size,members in PINS:
  data=(wheels/name).read_bytes();assert len(data)==size and hashlib.sha256(data).hexdigest()==sha
  with zipfile.ZipFile(io.BytesIO(data)) as z:
   n=0
   for f in z.infolist():
    p=pathlib.PurePosixPath(f.filename);assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(f.external_attr>>16)
    if f.is_dir():continue
    dest=reference/p;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);data=z.read(f);dest.write_bytes(data);assert dest.read_bytes()==data;n+=1
   assert n==members;count+=n
 return count
def bits(x): return struct.pack('>d',x)
def compare(a,b):
 ra=[float(v) for v in a.split()];rb=[float(v) for v in b.split()]
 assert len(ra)==len(rb)
 for x,y in zip(ra,rb):assert math.isfinite(x) and math.isfinite(y) and bits(x)==bits(y),(x,y)
 return len(ra),sum(v==0 for v in rb)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--wheel-dir',required=True,type=P);ap.add_argument('--rustc',required=True,type=P);a=ap.parse_args()
 converter=P(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 with tempfile.TemporaryDirectory(prefix='aor-rasterio-') as td:
  d=P(td);ref=d/'reference';ref.mkdir();members=unpack_wheels(a.wheel_dir.resolve(),ref)
  init='import sys,importlib.metadata; sys.path.insert(0,'+repr(str(ref))+'); import rasterio,affine; assert rasterio.__version__=="1.5.2" and affine.__version__=="3.0.1"; assert all(importlib.metadata.version(n)==v for n,v in '+repr([(x[0],x[1]) for x in PINS])+');'
  rng=random.Random(278)
  edges=[-1e6,1e6,-0.0,0.0,0,-1.,1.,-5e-324,5e-324,-1e-310,1e-310]
  rows=list(itertools.product((-0.0,0.0,0),repeat=6))
  rows += [tuple(edges[(i+j*3)%len(edges)] for j in range(6)) for i in range(len(edges))]
  rows += [tuple(rng.uniform(-1e6,1e6) for _ in range(6)) for i in range(1024)]
  # Test end-to-end patterns (imports, rebind, projections, both applications).
  blocks=[POSITIVE,"import rasterio.transform\nprint(rasterio.transform.from_origin(1,2,3,4).e)\n","from rasterio import transform\nprint(transform.from_origin(1,2,3,4).a)\n","import rasterio as r\nprint(r.transform.from_origin(1,2,3,4).f)\n"]
  subset=rows[:12]+rows[729:729+11]+rows[-64:]
  for start in range(0,len(subset),8):
   src=[]
   for j,(west,north,sx,sy,x,y) in enumerate(subset[start:start+8]):
    op="@" if j%2 else "*"
    src += [f"t=F({west!r},{north!r},{sx!r},{sy!r})","print(t.a,t.b,t.c,t.d,t.e,t.f)",f"x,y=t{op}({x!r},{y!r})","print(x,y)"]
   blocks.append(HEAD+"\n".join(src)+"\n")
  total=zeros=0;digest=hashlib.sha256()
  for i,source in enumerate(blocks):
   folder=d/f'pos{i}';folder.mkdir();path=folder/'test.py';path.write_text(source)
   py=run([sys.executable,'-I','-c',init+'exec(compile(open('+repr(str(path))+').read(),"synthetic","exec"))'],folder,env);ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',converter,path,'-o',rust],folder);ok(tr)
   assert b'mod py_rasterio' in rust.read_bytes() and b'py_rasterio::Origin::new' in rust.read_bytes()
   path.unlink()
   for mode in ('debug','opt'):
    exe=folder/'test';built=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*(['-O'] if mode=='opt' else []),rust,'-o',exe],folder,timeout=180);ok(built)
    got=run([exe],folder,env);ok(got);count,z=compare(got.stdout,py.stdout);total+=count;zeros+=z;digest.update(got.stdout);exe.unlink()
  # Direct runtime independent of translator: exact bit-pattern comparison
  # for all 729 signed/typed-zero combinations, boundary and random tuples.
  refscript=init+'''
import json,struct
from rasterio.transform import from_origin
for west,north,sx,sy,x,y in json.load(sys.stdin):
 t=from_origin(west,north,sx,sy)
 print(" ".join(struct.pack(">d",v).hex() for v in (*t[:6],*(t@(x,y)))))
'''
  py=run([sys.executable,'-I','-c',refscript],d,env,input=json.dumps(rows).encode());ok(py)
  wire="\n".join(" ".join([*(bits(v).hex() for v in row),str(int(type(row[3]) is int))]) for row in rows).encode()
  native=converter.parent/'native/rasterio.rs'
  harness=d/'direct.rs'
  harness.write_text('mod py_rt { pub type Pos=(usize,usize); pub fn fail(_p:Pos,m:&str)->! {eprintln!("{}",m);std::process::exit(1)} }\n'
    +'mod py_rasterio { include!('+json.dumps(str(native))+'); }\n'+'''
use std::io::{self,BufRead};
fn main(){
 let p=(1,1);
 let args:Vec<_>=std::env::args().collect();
 if args.len()>1{
  match args[1].as_str(){
   "nan"=>{let _=py_rasterio::Origin::new(f64::NAN,0.,0.,0.,false,p);},
   "bound"=>{let _=py_rasterio::Origin::new(0.,0.,1_000_001.,0.,false,p);},
   "inf"=>{let _=py_rasterio::Origin::new(0.,0.,0.,f64::INFINITY,false,p);},
   "index"=>{let t=py_rasterio::Origin::new(0.,0.,1.,1.,false,p);let _=t.coefficient(6,p);},
   "coord"=>{let t=py_rasterio::Origin::new(0.,0.,1.,1.,false,p);let _=t.apply(1.,f64::NEG_INFINITY,p);},
   _=>panic!()
  }
  return;
 }
 for line in io::stdin().lock().lines(){
  let line=line.unwrap();
  let w=line.split_ascii_whitespace().collect::<Vec<_>>();
  let f=|i:usize|f64::from_bits(u64::from_str_radix(w[i],16).unwrap());
  let t=py_rasterio::Origin::new(f(0),f(1),f(2),f(3),w[6]=="1",p);
  let (x,y)=t.apply(f(4),f(5),p);
  for i in 0..6{print!("{:016x} ",t.coefficient(i,p).to_bits());}
  println!("{:016x} {:016x}",x.to_bits(),y.to_bits());
 }
}
''')
  for mode in ('debug','opt'):
   exe=d/'direct';built=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*(['-O'] if mode=='opt' else []),harness,'-o',exe],d);ok(built)
   got=run([exe],d,env,input=wire);ok(got)
   assert got.stdout==py.stdout,(mode,len(got.stdout),len(py.stdout))
   for arg in ('nan','bound','inf','index','coord'):
    fail=run([exe,arg],d,env);assert fail.returncode==1 and not fail.stdout and b'rasterio' in fail.stderr,(arg,fail)
   exe.unlink()
  assert len(py.stdout.splitlines())==len(rows)
  # Atomic rejection across stdout, new file and existing output file.
  for i,(head,statement,line) in enumerate(CASES):
   folder=d/f'neg{i}';folder.mkdir();src=folder/'test.py';src.write_text(head+statement+'\n');rust=folder/'test.rs'
   for mode in ('stdout','new','existing'):
    if mode=='existing':rust.write_bytes(b'preserve')
    got=run([sys.executable,'-I',converter,src,*([] if mode=='stdout' else ['-o',rust])],folder)
    assert got.returncode!=0 and not got.stdout.strip() and re.search(rb'test\.py:'+str(line).encode()+rb':[1-9][0-9]*',got.stderr),(i,statement,mode,got.stdout,got.stderr)
    assert not (folder/'MUST_NOT_EXIST').exists()
    if mode=='existing':assert rust.read_bytes()==b'preserve'
    else:assert not rust.exists()
  folder=d/'inert';folder.mkdir();src=folder/'test.py';src.write_text('print(1)\n');got=run([sys.executable,'-I',converter,src],folder);ok(got)
  for head in (HEAD,'import rasterio\n','import rasterio.transform\n','import rasterio.transform as T\n','from rasterio import transform\n'):
   src.write_text(head+'print(1)\n');v=run([sys.executable,'-I',converter,src],folder);ok(v);assert v.stdout==got.stdout and b'py_rasterio' not in v.stdout
  print(f'PASS {members} pinned members, {len(blocks)} source blocks, {2*len(blocks)} Rust binaries, {total} projected f64 values, {zeros} signed zero components, {len(rows)} direct cases per mode / {8*len(rows)} exact projected bits and five guards per mode; direct stdout SHA256 {hashlib.sha256(py.stdout).hexdigest()}; {3*len(CASES)} atomic rejects; five inert imports; generated-source stdout SHA256 {digest.hexdigest()}')
if __name__=='__main__':main()
