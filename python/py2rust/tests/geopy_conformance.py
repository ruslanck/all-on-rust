#!/usr/bin/env python3
"""Actual synthetic geopy vs native Rust great-circle distances in the restricted domain."""
import argparse,hashlib,io,json,math,os,pathlib,random,stat,subprocess,sys,tempfile,zipfile
PINS=[{'version': '2.5.0', 'filename': 'geopy-2.5.0-py3-none-any.whl', 'sha256': '8ad8cc226b505ca4d272ae9a2eeba08b8a2c565fc9a04eaefc33ad49c32b51aa', 'size': 114619, 'members': 50}, {'version': '2.1', 'filename': 'geographiclib-2.1-py3-none-any.whl', 'sha256': 'e2a873b9b9e7fc38721ad73d5f4e6c9ed140d428a339970f505c07056997d40b', 'size': 40740, 'members': 16}]
HEAD='from geopy.distance import great_circle as G\n'
BASE='from geopy.distance import great_circle as G\nsame=G((-0.0,0),(0,-0.0)).km\nprint(same)\nprint(G((0,0),(0,1)).meters)\nprint(G([0,0],[0,180]).kilometers)\nprint(G((90,0),(90,180)).m)\nprint(G((12,180),(12,-180)).km)\n'
EXPECTED=[0.0, 111195.08372419143, 20015.115070354455, 7.80223577918898e-10, 1.5263476415546309e-12]
NEGATIVE=[('x=G((91,0),(0,0)).km', 1), ('x=G((0,181),(0,0)).km', 1), ('x=G((0,0),(-91,0)).km', 1), ('x=G((0,0),(0,-181)).km', 1), ('x=G((0,1e999),(0,0)).km', 1), ('x=G((False,0),(0,0)).km', 1), ('x=G((0,0,0),(0,0)).km', 1), ('x=G((0,),(0,0)).km', 1), ("x=G('0,0',(0,0)).km", 1), ('x=G((0,0),(0,0),radius=1).km', 1), ('x=G((0,0),(0,0),(1,1)).km', 1), ('x=G((0,0),(0,0)).miles', 1), ('x=G((0,0),(0,0))', 1), ('print(G((0,0),(0,0)))', 1), ('x=G((0,0),(0,0)).destination((0,0),0)', 1), ("x=G((0,0),(0,open('MUST_NOT_EXIST','w'))).km", 1), ('v=0\nx=G((0,v),(0,1)).km', 2), ('x=G((0,-(-1)),(0,1)).km', 1), ("x=G((0,0),(0,0))['km']", 1), ('from geopy import great_circle', 1), ('import geopy.distance', 1), ('from geopy.distance import great_circle as print', 1), ('from geopy.distance import *', 1), ('from geopy.distance import geodesic', 1), ('x=G(1).km', 1)]
P=pathlib.Path
def run(args,cwd,env=None,timeout=120):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=timeout)
def ok(x):
 assert x.returncode==0 and not x.stderr,(x.returncode,x.stdout,x.stderr)
def unpack(wheel,ref,PIN):
 data=wheel.read_bytes()
 assert hashlib.sha256(data).hexdigest()==PIN['sha256'] and len(data)==PIN['size']
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  n=0
  for f in z.infolist():
   path=pathlib.PurePosixPath(f.filename);assert not path.is_absolute() and '..' not in path.parts and not stat.S_ISLNK(f.external_attr>>16)
   if f.is_dir():continue
   dest=ref/path;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));n+=1
  assert n==PIN['members']
def compare(a,b,source):
 vals=[float(v) for v in a.splitlines()]; refs=[float(v) for v in b.splitlines()]
 assert len(vals)==len(refs)
 diff=0.
 for v,r,line in zip(vals,refs,[x for x in source.splitlines() if x.startswith("print(")]):
  assert v>=0 and math.isfinite(v) and math.isfinite(r) and math.isclose(v,r,abs_tol=1e-6 if ".m" in line else 1e-9,rel_tol=1e-12),(v,r)
  if v==0.0:assert math.copysign(1,v)>0
  diff=max(diff,abs(v-r))
 return len(vals),diff
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--wheel-dir',required=True,type=P);ap.add_argument('--rustc',required=True,type=P);a=ap.parse_args()
 conv=P(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 with tempfile.TemporaryDirectory(prefix='aor-geopy-') as td:
  d=P(td);ref=d/'reference';ref.mkdir()
  for pin in PINS:unpack(a.wheel_dir.resolve()/pin['filename'],ref,pin)
  init='import sys; sys.path.insert(0,'+repr(str(ref))+'); import geopy, geographiclib; assert geopy.__version__=="2.5.0" and geographiclib.__version__=="2.1";'
  rng=random.Random(275);points=[]
  edge=[-90.,-45.,-1.,-0.,0.,1.,45.,90.,-1e-310,1e-310,-1e-16,1e-16,-5e-324,5e-324]
  for x in edge:
   for y in edge:points.append((x,180.,y,-180.))
  for i in range(384):
   points.append((rng.uniform(-90,90),rng.uniform(-180,180),rng.uniform(-90,90),rng.uniform(-180,180)))
  for i in range(128):
   x=rng.uniform(-90,90);y=rng.uniform(-180,180);points.append((x,y,-x,rng.choice([-180.,180.])))
  points.extend([(0.,0.,0.,180.),(90.,0.,-90.,0.),(0.,-180.,0.,180.),(0.,0.,0.,0.),(-90.,0.,-90.,180.)])
  blocks=[BASE]
  for i in range(0,len(points),32):
   blocks.append(HEAD+''.join(f"print(G(({x!r},{y!r}),({z!r},{w!r})).{['km','meters','kilometers','m'][j%4]})\n" for j,(x,y,z,w) in enumerate(points[i:i+32])))
  total=0;merr=0.;digest=hashlib.sha256()
  for i,s in enumerate(blocks):
   folder=d/f'pos{i}';folder.mkdir();path=folder/'test.py';path.write_text(s)
   py=run([sys.executable,'-I','-c',init+'exec(compile(open('+repr(str(path))+').read(),"synthetic","exec"))'],folder,env);ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',conv,path,'-o',rust],folder);ok(tr);assert b'mod py_geopy' in rust.read_bytes()
   path.unlink()
   for opt in ([],['-O']):
    exe=folder/'test';cp=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*opt,rust,'-o',exe],folder,timeout=180);ok(cp)
    got=run([exe],folder,env);ok(got);cnt,err=compare(got.stdout,py.stdout,s);total+=cnt;merr=max(merr,err);digest.update(got.stdout);exe.unlink()
  for i,(statement,line) in enumerate(NEGATIVE):
   folder=d/f'neg{i}';folder.mkdir();path=folder/'test.py';path.write_text(HEAD+statement+'\n');rust=folder/'test.rs'
   for mode in ([str(path),'-o',str(rust)],[str(path)]):
    got=run([sys.executable,'-I',conv,*mode],folder)
    assert got.returncode!=0 and not got.stdout and not rust.exists() and not (folder/'MUST_NOT_EXIST').exists() and b': error:' in got.stderr,(i,statement,mode,got.stdout,got.stderr)
   rust.write_bytes(b'preserve this existing result')
   got=run([sys.executable,'-I',conv,path,'-o',rust],folder)
   assert got.returncode!=0 and not got.stdout and rust.read_bytes()==b'preserve this existing result' and not (folder/'MUST_NOT_EXIST').exists() and b': error:' in got.stderr,(i,statement,got.stdout,got.stderr)
  print(f'PASS {len(blocks)} source blocks, {2*len(blocks)} Rust binaries, {total} projected distances, {3*len(NEGATIVE)} atomic rejects; max absolute error {merr}; stdout sha256 {digest.hexdigest()}')
if __name__=='__main__':main()
