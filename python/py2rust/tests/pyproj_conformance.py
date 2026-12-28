#!/usr/bin/env python3
"""Actual synthetic pyproj vs generated native Rust; pinned local offline reference."""
import argparse,hashlib,io,json,math,os,pathlib,random,stat,subprocess,sys,tempfile,zipfile
PINS = [{'module': 'pyproj', 'version': '3.8.0', 'filename': 'pyproj-3.8.0-cp312-cp312-manylinux_2_28_x86_64.whl', 'url': 'https://files.pythonhosted.org/packages/5f/ed/035354de8fbc1c1350f5b7f66361995f187d89675622eb63016bf7261dd5/pyproj-3.8.0-cp312-cp312-manylinux_2_28_x86_64.whl', 'sha256': '6b34cec6bdd66b721980c003cc2a0fce0cab7949444ad037fc2a7ecb6f3b996c', 'members': 86}, {'module': 'certifi', 'version': '2026.11.20', 'filename': 'certifi-2026.11.20-py3-none-any.whl', 'url': 'https://files.pythonhosted.org/packages/6d/39/5eec3296860b94ac20bb8ed807725b88f6adfab3f343df592afd975f5f86/certifi-2026.11.20-py3-none-any.whl', 'sha256': '7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f', 'members': 12}]
HEAD="from pyproj import Transformer as T\n"
CONSTRUCT="T.from_crs(4326,3857,always_xy=True)"
POSITIVE="""from pyproj import Transformer as T
import pyproj as P
import pyproj
t=T.from_crs(4326,3857,always_xy=True)
a=t
t=P.Transformer.from_crs('EPSG:4326','EPSG:3857',always_xy=True)
x,y=a.transform(180,0)
print(x,y)
x,y=t.transform(0,85.0511287798066)
print(x,y)
[x,y]=pyproj.Transformer.from_crs(4326,'EPSG:3857',always_xy=True).transform(-0.0,-0.0)
print(x,y)
x,y=a.transform(-180,-85)
print(x,y)
"""
EXPECTED=[(20037508.342789244,0.0),(0.0,20037508.342789248),(0.0,0.0),(-20037508.342789244,-19971868.880408566)]
NEGATIVE=[
("t=T.from_crs(3857,4326,always_xy=True)",1),
("t=T.from_crs(4326,3857)",1),
("t=T.from_crs(4326,3857,always_xy=False)",1),
("t=T.from_crs(4326,3857,always_xy=1)",1),
("t=T.from_crs(4326,3857,always_xy=True,force_over=True)",1),
("t=T.from_crs('4326','EPSG:3857',always_xy=True)",1),
("t=T.from_crs(4326,3857.0,always_xy=True)",1),
("t=T.from_crs(4326,open('MUST_NOT_EXIST','w'),always_xy=True)",1),
("t=T()",1),
("t="+CONSTRUCT+"\nx,y=t.transform(181,0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(-180.1,0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(0,85.1)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(0,-90)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(1e999,0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(True,0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform([0],[0])",2),
("t="+CONSTRUCT+"\nx,y=t.transform(0,0,errcheck=True)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(0,0,0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(-(-1),0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform(open('MUST_NOT_EXIST','w'),0)",2),
("t="+CONSTRUCT+"\nz=1\nx,y=t.transform(z,0)",3),
("t="+CONSTRUCT+"\nx=t.transform(0,0)",2),
("t="+CONSTRUCT+"\nx,x=t.transform(0,0)",2),
("t="+CONSTRUCT+"\nx,y=t.transform_bounds(0,0)",2),
("t="+CONSTRUCT+"\nprint(t)",2),
("t="+CONSTRUCT+"\nprint(t==t)",2),
("t="+CONSTRUCT+"\nprint(bool(t))",2),
("t="+CONSTRUCT+"\nprint(t.crs)",2),
("t="+CONSTRUCT+"\nt.transform(0,0)",2),
("from pyproj import Geod",1),
("import pyproj as print",1),
("import pyproj.crs",1),
("from pyproj import *",1),
("T=1",1),
("__builtins__="+CONSTRUCT,1),
]

P=pathlib.Path
def run(args,cwd,env=None,timeout=120):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=timeout)
def assert_ok(x):
 assert x.returncode==0 and not x.stderr,(x.returncode,x.stdout,x.stderr)
def unpack_wheels(wheels,reference):
 for pin in PINS:
  data=(wheels/pin['filename']).read_bytes()
  assert hashlib.sha256(data).hexdigest()==pin['sha256']
  with zipfile.ZipFile(io.BytesIO(data)) as z:
   count=0
   for f in z.infolist():
    p=pathlib.PurePosixPath(f.filename);assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(f.external_attr>>16)
    if f.is_dir():continue
    dest=reference/p;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));count+=1
   assert count==pin['members']
def compare(a,b):
 ra=[tuple(map(float,l.split())) for l in a.decode().splitlines()]
 rb=[tuple(map(float,l.split())) for l in b.decode().splitlines()]
 assert len(ra)==len(rb)
 maximum=0.
 for x,y in zip(ra,rb):
  assert len(x)==len(y)==2
  for actual,ref in zip(x,y):
   assert math.isfinite(actual) and math.isfinite(ref) and math.isclose(actual,ref,abs_tol=1e-8,rel_tol=1e-12),(actual,ref)
   if ref==0.0:assert actual==0.0 and math.copysign(1,actual)==math.copysign(1,ref)==1.0,(actual,ref)
   elif abs(ref)<1e-290:
    assert math.copysign(1,actual)==math.copysign(1,ref) and actual!=0.0 and math.isclose(actual,ref,abs_tol=5e-324*6378137,rel_tol=1e-12)
   maximum=max(maximum,abs(actual-ref))
 return len(ra),maximum
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--wheel-dir',required=True,type=P);ap.add_argument('--rustc',required=True,type=P);a=ap.parse_args()
 converter=P(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC','PROJ_NETWORK':'OFF'}
 with tempfile.TemporaryDirectory(prefix='aor-pyproj-') as td:
  d=P(td);ref=d/'reference';ref.mkdir();unpack_wheels(a.wheel_dir.resolve(),ref)
  init='import sys; sys.path.insert(0,'+repr(str(ref))+'); import pyproj, certifi; assert pyproj.__version__=="3.8.0" and pyproj.proj_version_str=="9.8.1" and certifi.__version__=="2026.11.20"; pyproj.network.set_network_enabled(False); assert not pyproj.network.is_network_enabled();'
  rng=random.Random(274);edge=[-180,-0.0,0.0,180,-1e-310,1e-310,-2e-322,2e-322,-1e-322,1e-322,-5e-324,5e-324];lat=[-85.0511287798066,-0.0,0.0,85.0511287798066,-1e-310,1e-310,-2e-322,2e-322,-1e-322,1e-322,-5e-324,5e-324]
  pairs=[(x,y) for x in edge for y in lat]+[(rng.uniform(-180,180),rng.uniform(-85.0511287798066,85.0511287798066)) for _ in range(512)]
  # Modest batches avoid optimized compilation timeouts.
  blocks=[POSITIVE]
  for i in range(0,len(pairs),32):
   blocks.append(HEAD+'t='+CONSTRUCT+'\na=t\n'+''.join(f"x,y=a.transform({x!r},{y!r})\nprint(x,y)\n" for x,y in pairs[i:i+32]))
  total=0;merr=0.;digest=hashlib.sha256()
  for i,source in enumerate(blocks):
   folder=d/f'pos{i}';folder.mkdir();path=folder/'test.py';path.write_text(source)
   py=run([sys.executable,'-I','-c',init+'exec(compile(open('+repr(str(path))+').read(), "synthetic", "exec"))'],folder,env)
   assert_ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',converter,path,'-o',rust],folder);assert_ok(tr)
   assert b'mod py_pyproj' in rust.read_bytes()
   path.unlink()
   for mode in ('debug','opt'):
    exe=folder/'test';built=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*(['-O'] if mode=='opt' else []),rust,'-o',exe],folder,timeout=180);assert_ok(built)
    got=run([exe],folder,env);assert_ok(got)
    count,err=compare(got.stdout,py.stdout);total+=count;merr=max(merr,err);digest.update(got.stdout)
    exe.unlink()
  for i,(statement,line) in enumerate(NEGATIVE):
   folder=d/f'neg{i}';folder.mkdir();src=folder/'test.py';src.write_text(HEAD+statement+'\n');rust=folder/'test.rs';got=run([sys.executable,'-I',converter,src,'-o',rust],folder)
   assert got.returncode!=0 and not rust.exists() and not (folder/'MUST_NOT_EXIST').exists(),(i,statement,got.stdout,got.stderr)
  print(f'PASS {len(blocks)} source blocks, {2*len(blocks)} Rust binaries, {total} projected pairs, {len(NEGATIVE)} atomic rejects; max absolute error {merr}; stdout sha256 {digest.hexdigest()}')
if __name__=='__main__':main()
