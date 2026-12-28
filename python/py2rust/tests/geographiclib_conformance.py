#!/usr/bin/env python3
"""Actual synthetic geographiclib vs native Rust WGS84 distances in the restricted domain."""
import argparse,hashlib,io,json,math,os,pathlib,random,stat,subprocess,sys,tempfile,zipfile
PIN={'version':'2.1','filename':'geographiclib-2.1-py3-none-any.whl','sha256':'e2a873b9b9e7fc38721ad73d5f4e6c9ed140d428a339970f505c07056997d40b','size':40740,'members':16}
HEAD="from geographiclib.geodesic import Geodesic as G\n"
BASE=HEAD+"""same=G.WGS84.Inverse(-0.0,0,0,-0.0)['s12']
print(same)
print(G.WGS84.Inverse(0,0,0,1)['s12'])
print(G.WGS84.Inverse(-80,10,80,10)['s12'])
print(G.WGS84.Inverse(-30,-10,40,-10)['s12'])
print(G.WGS84.Inverse(0,-85,0,85)['s12'])
"""
EXPECTED=[0.0,111319.49079327357,17770279.74387375,7749642.428290899,18924313.434856508]
NEGATIVE=[
 ("x=G.WGS84.Inverse(0,0,1,1)['s12']",1),
 ("x=G.WGS84.Inverse(0,-86,0,85)['s12']",1),
 ("x=G.WGS84.Inverse(0,-180,0,180)['s12']",1),
 ("x=G.WGS84.Inverse(-81,0,0,0)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,81,0)['s12']",1),
 ("x=G.WGS84.Inverse(0,181,0,181)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,0,1e999)['s12']",1),
 ("x=G.WGS84.Inverse(0,True,0,1)['s12']",1),
 ("x=G.WGS84.Inverse(0,[0],0,1)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,0,1,1024)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,0,1,outmask=1024)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,0,1)['azi1']",1),
 ("x=G.WGS84.Inverse(0,0,0,1)",1),
 ("print(G.WGS84.Inverse(0,0,0,1))",1),
 ("x=G.WGS84.Direct(0,0,0,1)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,0,open('MUST_NOT_EXIST','w'))['s12']",1),
 ("v=0\nx=G.WGS84.Inverse(0,v,0,1)['s12']",2),
 ("x=G.WGS84.Inverse(0,-(-1),0,1)['s12']",1),
 ("x=G.WGS84.Inverse(0,0,0,1)[:]",1),
 ("x=G.WGS84.Inverse(0,0,0,1).get('s12')",1),
 ("from geographiclib import Geodesic",1),
 ("import geographiclib.geodesic",1),
 ("from geographiclib.geodesic import Geodesic as print",1),
 ("from geographiclib.geodesic import *",1),
 ("from geographiclib.geodesic import GeodesicLine",1),
 ("x=G(6378137,0)",1),
]
P=pathlib.Path
def run(args,cwd,env=None,timeout=120):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=timeout)
def ok(x):
 assert x.returncode==0 and not x.stderr,(x.returncode,x.stdout,x.stderr)
def unpack(wheel,ref):
 data=wheel.read_bytes()
 assert hashlib.sha256(data).hexdigest()==PIN['sha256'] and len(data)==PIN['size']
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  n=0
  for f in z.infolist():
   path=pathlib.PurePosixPath(f.filename);assert not path.is_absolute() and '..' not in path.parts and not stat.S_ISLNK(f.external_attr>>16)
   if f.is_dir():continue
   dest=ref/path;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));n+=1
  assert n==PIN['members']
def compare(a,b):
 vals=[float(v) for v in a.splitlines()]; refs=[float(v) for v in b.splitlines()]
 assert len(vals)==len(refs)
 diff=0.
 for v,r in zip(vals,refs):
  assert v>=0 and math.isfinite(v) and math.isfinite(r) and math.isclose(v,r,abs_tol=1e-6,rel_tol=1e-12),(v,r)
  if v==0.0:assert math.copysign(1,v)>0
  diff=max(diff,abs(v-r))
 return len(vals),diff
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--wheel-dir',required=True,type=P);ap.add_argument('--rustc',required=True,type=P);a=ap.parse_args()
 conv=P(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 with tempfile.TemporaryDirectory(prefix='aor-geographiclib-') as td:
  d=P(td);ref=d/'reference';ref.mkdir();unpack(a.wheel_dir.resolve()/PIN['filename'],ref)
  init='import sys; sys.path.insert(0,'+repr(str(ref))+'); import geographiclib; assert geographiclib.__version__=="2.1";'
  rng=random.Random(274)
  points=[]
  edge=[-80.,-45.,-1.,-0.,0.,1.,45.,80.,-1e-310,1e-310,-1e-16,1e-16,-5e-324,5e-324]
  for x in edge:
   for y in edge:points.append((x,180.,y,180.))
  for i in range(256):
   lon=rng.uniform(-180,180);points.append((rng.uniform(-80,80),lon,rng.uniform(-80,80),lon))
  for i in range(256):
   x=rng.uniform(-180,180);y=rng.uniform(max(-180,x-170),min(180,x+170));points.append((0.,x,-0.,y))
  for x,y in [(-85,85),(85,-85),(-180,-10),(10,180),(-0.,0.),(5e-324,0.)]:points.append((0.,x,0.,y))
  blocks=[BASE]
  for i in range(0,len(points),32):
   blocks.append(HEAD+''.join(f"print(G.WGS84.Inverse({x!r},{y!r},{z!r},{w!r})['s12'])\n" for x,y,z,w in points[i:i+32]))
  total=0;merr=0.;digest=hashlib.sha256()
  for i,s in enumerate(blocks):
   folder=d/f'pos{i}';folder.mkdir();path=folder/'test.py';path.write_text(s)
   py=run([sys.executable,'-I','-c',init+'exec(compile(open('+repr(str(path))+').read(),"synthetic","exec"))'],folder,env);ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',conv,path,'-o',rust],folder);ok(tr);assert b'mod py_geographiclib' in rust.read_bytes()
   path.unlink()
   for opt in ([],['-O']):
    exe=folder/'test';cp=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*opt,rust,'-o',exe],folder,timeout=180);ok(cp)
    got=run([exe],folder,env);ok(got);cnt,err=compare(got.stdout,py.stdout);total+=cnt;merr=max(merr,err);digest.update(got.stdout);exe.unlink()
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
