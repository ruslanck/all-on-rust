#!/usr/bin/env python3
"""Offline synthetic Shapely 2.2.0 GEOS / native Rust point distance conformance."""
import argparse,hashlib,io,math,os,pathlib,random,stat,subprocess,sys,tempfile,zipfile
P=pathlib.Path
PINS=[
 ("shapely-2.2.0-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl","650a5f4d8a8e3c96982079d8c99b6ddbe6602bbd1e34c75c2b95dbc0d28ac997",149),
 ("numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl","704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507",924)]
HEAD='from shapely.geometry import Point as P\n'
POSITIVE='from shapely.geometry import Point as P\nimport shapely.geometry as geo\nfrom shapely import geometry as g\nimport shapely.geometry\nfrom shapely import Point as Q\na=P(0,0)\nb=geo.Point(3,4)\nalias=a\na=g.Point(1000000,-1000000)\nprint(alias.distance(b))\nprint(a.distance(shapely.geometry.Point(-1000000,1000000)))\nprint(Q(-0.0,0.0).distance(P(0,0)))\nprint(P(0,0).distance(P(1e-160,1e-160)))\nprint(P(0,0).distance(P(1e-200,1e-200)))\nprint(shapely.Point(1,1).distance(b))\n'
EXPECTED=[5.0, 2828427.12474619, 0.0, 1.4142056902605667e-160, 0.0, 3.605551275463989]
NEGATIVE=[('p=P()', 1), ('p=P([0,1])', 1), ('p=P(0,1,2)', 1), ('p=P(x=0,y=1)', 1), ('p=P(True,0)', 1), ('p=P(1000001,0)', 1), ('p=P(-1000000.1,0)', 1), ('p=P(1e309,0)', 1), ('p=P(-(-1),0)', 1), ('x=0\np=P(x,1)', 2), ("p=P(open('MUST_NOT_EXIST','w'),0)", 1), ('p=P(0,0)\np.distance(1)', 2), ('p=P(0,0)\np.distance(other=P(1,1))', 2), ('p=P(0,0)\np.distance(P(1,1),P(2,2))', 2), ("p=P(0,0)\np.distance(open('MUST_NOT_EXIST','w'))", 2), ('p=P(0,0)\nprint(p.buffer(1))', 2), ('p=P(0,0)\nprint(p.x)', 2), ('p=P(0,0)\nprint(p)', 2), ('p=P(0,0)\nprint(bool(p))', 2), ('p=P(0,0)\nprint(p==p)', 2), ('p=P(0,0)\nprint(p is p)', 2), ('p=P(0,0)\np.x=1', 2), ('p=P(0,0)\nprint(len(p))', 2), ('p=P(0,0)\nprint(p[0])', 2), ('from shapely.geometry import Polygon', 1), ('from shapely import distance', 1), ('import shapely.geometry as print', 1), ('import shapely.ops', 1), ('from shapely.geometry import *', 1), ('P=1', 1), ('print=P(0,0)', 1), ('__builtins__=P(0,0)', 1), ('_private=P(0,0)', 1), ('def f() -> float:\n    return P(0,0).distance(P(1,1))', 2)]

def run(args,cwd,env=None,timeout=120):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=timeout)
def ok(x):assert x.returncode==0 and not x.stderr,(x.returncode,x.stdout,x.stderr)
def unpack(wheels,reference):
 for file,sha,members in PINS:
  candidates=[p/file for p in wheels if (p/file).is_file()];assert candidates
  data=candidates[0].read_bytes();assert hashlib.sha256(data).hexdigest()==sha
  with zipfile.ZipFile(io.BytesIO(data)) as z:
   count=0
   for f in z.infolist():
    p=pathlib.PurePosixPath(f.filename);assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(f.external_attr>>16)
    if f.is_dir():continue
    dest=reference/p;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));count+=1
   assert count==members
def compare(got,expected):
 a=[float(l) for l in got.decode().splitlines()];b=[float(l) for l in expected.decode().splitlines()]
 assert len(a)==len(b)
 maxrel=0.0;zeros=0
 for x,y in zip(a,b):
  assert math.isfinite(x) and math.isfinite(y) and math.isclose(x,y,rel_tol=1e-12,abs_tol=0.0),(x,y)
  if y==0.0:
   assert x==0.0 and math.copysign(1,x)==math.copysign(1,y)==1.0,(x,y)
   zeros+=1
  else:maxrel=max(maxrel,abs(x-y)/abs(y))
 return len(a),zeros,maxrel
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--wheel-dir',required=True,type=P,action='append');ap.add_argument('--rustc',required=True,type=P);a=ap.parse_args()
 converter=P(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 with tempfile.TemporaryDirectory(prefix='aor-shapely-') as td:
  d=P(td);ref=d/'reference';ref.mkdir();unpack([p.resolve() for p in a.wheel_dir],ref)
  init='import sys; sys.path.insert(0,'+repr(str(ref))+'); import shapely, numpy; assert shapely.__version__=="2.2.0" and shapely.geos_version_string=="3.14.1" and numpy.__version__=="2.5.5";'
  rng=random.Random(272)
  edges=[-1e6,1e6,-0.0,0.0,-5e-324,5e-324,-1e-200,1e-200,-1e-160,1e-160,-1e-154,1e-154,1.0,-1.0]
  pairs=[(x,y,0.0,0.0) for x in edges for y in edges]
  pairs += [tuple(rng.uniform(-1e6,1e6) for _ in range(4)) for i in range(256)]
  pairs += [tuple(math.ldexp(rng.uniform(-1,1),rng.randint(-1074,19)) for _ in range(4)) for i in range(256)]
  pairs += [(x,y,x,y) for x,y in zip(edges,edges)]
  blocks=[POSITIVE]
  for i in range(0,len(pairs),36):
   blocks.append(HEAD+''.join(f"print(P({x!r},{y!r}).distance(P({u!r},{v!r})))\n" for x,y,u,v in pairs[i:i+36]))
  total=zeros=0;maxrel=0.0;digest=hashlib.sha256()
  for i,source in enumerate(blocks):
   folder=d/f'pos{i}';folder.mkdir();path=folder/'test.py';path.write_text(source)
   py=run([sys.executable,'-I','-c',init+'exec(compile(open('+repr(str(path))+').read(),"synthetic","exec"))'],folder,env);ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',converter,path,'-o',rust],folder);ok(tr);assert b'mod py_shapely' in rust.read_bytes()
   path.unlink()
   for mode in ('debug','opt'):
    exe=folder/'test';built=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*(['-O'] if mode=='opt' else []),rust,'-o',exe],folder,timeout=180);ok(built)
    got=run([exe],folder,env);ok(got);n,z,r=compare(got.stdout,py.stdout);total+=n;zeros+=z;maxrel=max(maxrel,r);digest.update(got.stdout);exe.unlink()
  for i,(statement,line) in enumerate(NEGATIVE):
   folder=d/f'neg{i}';folder.mkdir();src=folder/'test.py';src.write_text(HEAD+statement+'\n');rust=folder/'test.rs';got=run([sys.executable,'-I',converter,src,'-o',rust],folder)
   assert got.returncode!=0 and not rust.exists() and not (folder/'MUST_NOT_EXIST').exists(),(i,statement,got.stdout,got.stderr)
  print(f'PASS {len(blocks)} source blocks, {2*len(blocks)} actual Rust binaries, {total} distance projections ({zeros} positive zero results), {len(NEGATIVE)} atomic rejects; max relative error {maxrel}; stdout sha256 {digest.hexdigest()}')
if __name__=='__main__':main()
