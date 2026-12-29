#!/usr/bin/env python3
"""Actual pinned geojson 3.3.0 against canonical native Feature roundtrip."""
import argparse,hashlib,io,pathlib as P,random,stat,subprocess as sp,sys,tempfile,zipfile,string
PIN="a2d885187eeaa8b357600b3fcc9d963cb4300d1694196636dbd7eddc82fd0825"
HEAD="from geojson import Feature as F, Point as P, dumps as D, loads as L\n"
BASE=HEAD+'''s=D(F(geometry=P((12,45)),properties={"name":"Park"}))
print(s)
print(L(s)["geometry"]["coordinates"][0])
print(L(s)["geometry"]["coordinates"][1])
print(L(s)["properties"]["name"])
print(L(s)["type"])
print(L(s)["geometry"]["type"])
'''
EXPECTED='{"type": "Feature", "geometry": {"type": "Point", "coordinates": [12, 45]}, "properties": {"name": "Park"}}\n12\n45\nPark\nFeature\nPoint\n'
NEGATIVE=[
("print(D(P((1,2))))",1),("print(P((1,2)))",1),("x=F(geometry=P((1,2)),properties={'name':'x'})",1),
("print(D(F(geometry=P((181,0)),properties={'name':'x'})))",1),
("print(D(F(geometry=P((0,91)),properties={'name':'x'})))",1),
("print(D(F(geometry=P((True,0)),properties={'name':'x'})))",1),
("print(D(F(geometry=P((1.0,0)),properties={'name':'x'})))",1),
("print(D(F(geometry=P((1,2,3)),properties={'name':'x'})))",1),
("print(D(F(geometry=P((1,2)),properties={'name':'é'})))",1),
("print(D(F(geometry=P((1,2)),properties={'name':'x','other':'a'})))",1),
("print(D(F(geometry=P((1,2)),properties={'name':1})))",1),
("print(D(F(geometry=P((1,2)),properties={'name':'x'},id='a')))",1),
("print(D(F(geometry=P((1,2)),properties={'name':'x'}),sort_keys=True))",1),
("print(L('{}'))",1),("print(L('{}')['geometry'])",1),("print(L('{}')['geometry']['coordinates'][2])",1),
("print(L('{}',object_hook=print)['type'])",1),
("print(L(open('MUST_NOT_EXIST','w'))['type'])",1),("from geojson import Polygon",1),
("from geojson import Point as print",1),("from geojson import *",1)]
def run(args,cwd,env=None):
 return sp.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=180)
def ok(r):assert r.returncode==0 and not r.stderr,(r.returncode,r.stdout[-1000:],r.stderr[-2000:])
def main():
 a=argparse.ArgumentParser();a.add_argument('--wheel-dir',required=True,type=P.Path);a.add_argument('--rustc',required=True,type=P.Path);a=a.parse_args()
 conv=P.Path(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 with tempfile.TemporaryDirectory(prefix='aor-geojson-') as td:
  d=P.Path(td);ref=d/'reference';wheel=a.wheel_dir.resolve()/'geojson-3.3.0-py3-none-any.whl';b=wheel.read_bytes();assert len(b)==15181 and hashlib.sha256(b).hexdigest()==PIN
  with zipfile.ZipFile(io.BytesIO(b)) as z:
   n=0
   for f in z.infolist():
    p=P.PurePosixPath(f.filename);assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(f.external_attr>>16)
    if f.is_dir():continue
    dest=ref/p;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));n+=1
   assert n==15
  init=f"import sys;sys.path.insert(0,{str(ref)!r});import geojson;assert geojson.__version__=='3.3.0';"
  rng=random.Random(276);alpha=''.join(chr(c) for c in range(32,127) if c not in (34,92))
  pairs=[(-180,-90,''),(180,90,alpha[:64]),(0,0,' ')]
  pairs += [(rng.randint(-180,180),rng.randint(-90,90),''.join(rng.choices(alpha,k=rng.randint(0,64)))) for _ in range(128)]
  blocks=[BASE]
  for i in range(0,len(pairs),16):
   text=HEAD+"import geojson as G\n"
   for x,y,name in pairs[i:i+16]:
    text+=f"s=D(F(properties={{'name':{name!r}}},geometry=P([{x},{y}])))\nprint(s)\nprint(G.loads(s)['geometry']['coordinates'][0])\nprint(L(s)['geometry']['coordinates'][1])\nprint(L(s)['properties']['name'])\n"
   blocks.append(text)
  h=hashlib.sha256();lines=0
  for i,s in enumerate(blocks):
   folder=d/f'p{i}';folder.mkdir();path=folder/'test.py';path.write_text(s)
   py=run([sys.executable,'-I','-c',init+s],folder,env);ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',conv,path,'-o',rust],folder);ok(tr);assert b'mod py_geojson' in rust.read_bytes()
   path.unlink()
   for opt in ([],['-O']):
    exe=folder/'test';cp=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*opt,rust,'-o',exe],folder);ok(cp);got=run([exe],folder,env);ok(got);assert got.stdout==py.stdout,(i,got.stdout,py.stdout);h.update(got.stdout);lines+=len(got.stdout.splitlines());exe.unlink()
  for i,(statement,line) in enumerate(NEGATIVE):
   folder=d/f'n{i}';folder.mkdir();path=folder/'test.py';path.write_text(HEAD+statement+'\n');rust=folder/'test.rs'
   for mode in ([path,'-o',rust],[path]):
    got=run([sys.executable,'-I',conv,*mode],folder);assert got.returncode!=0 and not got.stdout and not rust.exists() and not (folder/'MUST_NOT_EXIST').exists(),(i,statement,got.stdout,got.stderr)
   rust.write_bytes(b'preserve');got=run([sys.executable,'-I',conv,path,'-o',rust],folder);assert got.returncode!=0 and not got.stdout and rust.read_bytes()==b'preserve' and not (folder/'MUST_NOT_EXIST').exists()
  for i,s in enumerate(['{}',EXPECTED.splitlines()[0].replace('[12, 45]','[012, 45]'),EXPECTED.splitlines()[0].replace('Park','a"b'),EXPECTED.splitlines()[0].replace('[12, 45]','[181, 45]'), ' '*300]):
   folder=d/f'bad{i}';folder.mkdir();path=folder/'test.py';path.write_text(HEAD+f"print(L({s!r})['type'])\n");rust=folder/'test.rs';ok(run([sys.executable,'-I',conv,path,'-o',rust],folder));exe=folder/'test';ok(run([a.rustc.resolve(),'--edition=2021','-Awarnings',rust,'-o',exe],folder));got=run([exe],folder,env);assert got.returncode!=0 and not got.stdout and b'canonical bounded Feature JSON' in got.stderr
  print(f'PASS {len(blocks)} source blocks, {2*len(blocks)} Rust binaries, {lines} exact lines, {3*len(NEGATIVE)} atomic rejects, 5 runtime rejects; stdout sha256 {h.hexdigest()}')
if __name__=='__main__':main()
