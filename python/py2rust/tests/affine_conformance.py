#!/usr/bin/env python3
"""Actual pinned affine 3.0.1 reference versus generated native Rust."""
import argparse,hashlib,io,json,math,os,pathlib,random,stat,struct,subprocess,sys,tempfile,zipfile
PINS=[
 ("affine","3.0.1","affine-3.0.1-py3-none-any.whl","cda3b303325e7bf2bf34817e68753a0d1c4cacbdd451fe67c4878dc2ecbaa540",10887,7),
 ("attrs","26.1.0","attrs-26.1.0-py3-none-any.whl","c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309",67548,35),
]
HEAD='from affine import Affine as A\n'
BASE='t=A.translation(1,-2)\n'
POSITIVE='from affine import Affine as A\nimport affine as F\nimport affine\nt=A.translation(3,-2)\nalias=t\nt=F.Affine.translation(-4,7)\nx,y=alias*(1,5)\nprint(x,y)\n[x,y]=t@[2,-3]\nprint(x,y)\nx,y=affine.Affine.translation(-0.0,-0.0)*(-0.0,-0.0)\nprint(x,y)\nx,y=alias@(0,0)\nprint(x,y)\n'
EXPECTED=[(4.0, 3.0), (-2.0, 4.0), (-0.0, -0.0), (3.0, -2.0)]
NEGATIVE=[('t=A.translation(1)', 1), ('t=A.translation(1,2,3)', 1), ('t=A.translation(xoff=1,yoff=2)', 1), ('t=A.translation(True,0)', 1), ('t=A.translation(1e999,0)', 1), ('t=A.translation(1000000.1,0)', 1), ('t=A.translation(0,-1000001)', 1), ('z=2\nt=A.translation(z,0)', 2), ('t=A.translation(-(-1),0)', 1), ("t=A.translation(open('MUST_NOT_EXIST','w'),0)", 1), ('t=A.scale(2)', 1), ('t=A(1,0,1,0,1,2)', 1), ('t=A.identity()', 1), ('t=A.translation(1,-2)\nx,y=t*(1,)', 2), ('t=A.translation(1,-2)\nx,y=t*(1,2,3)', 2), ('t=A.translation(1,-2)\nx,y=t*(True,1)', 2), ('t=A.translation(1,-2)\nx,y=t*(1e999,0)', 2), ('t=A.translation(1,-2)\nx,y=t*(-1000001,0)', 2), ('t=A.translation(1,-2)\nx,y=t+(1,2)', 2), ("t=A.translation(1,-2)\nx,y=t*open('MUST_NOT_EXIST','w')", 2), ('t=A.translation(1,-2)\nz=1\nx,y=t*(z,2)', 3), ('t=A.translation(1,-2)\nv=t*(1,2)', 2), ('t=A.translation(1,-2)\nprint(t*(1,2))', 2), ('t=A.translation(1,-2)\nx,x=t*(1,2)', 2), ('t=A.translation(1,-2)\nx,print=t*(1,2)', 2), ('t=A.translation(1,-2)\nx,y=(1,2)*t', 2), ('t=A.translation(1,-2)\nx,y=t*t', 2), ('t=A.translation(1,-2)\nx,y=t@t', 2), ('t=A.translation(1,-2)\nprint(t)', 2), ('t=A.translation(1,-2)\nprint(t==t)', 2), ('t=A.translation(1,-2)\nprint(bool(t))', 2), ('t=A.translation(1,-2)\nprint(t.c)', 2), ('t=A.translation(1,-2)\nt.c=2', 2), ('t=A.translation(1,-2)\nt*=2', 2), ('from affine import AffineError', 1), ('import affine as print', 1), ('from affine import *', 1), ('A=1', 1), ('__builtins__=A.translation(0,0)', 1)]

P=pathlib.Path
def run(args,cwd,env=None,timeout=120):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=timeout)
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
    dest=reference/p;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));n+=1
   assert n==members;n_checked=n;count+=n_checked
 return count
def compare(a,b):
 ra=[tuple(map(float,l.split())) for l in a.decode().splitlines()]
 rb=[tuple(map(float,l.split())) for l in b.decode().splitlines()]
 assert len(ra)==len(rb);zero=0
 for x,y in zip(ra,rb):
  assert len(x)==len(y)==2
  for actual,ref in zip(x,y):
   assert math.isfinite(actual) and math.isfinite(ref)
   assert struct.pack(">d",actual)==struct.pack(">d",ref),(actual,ref)
   zero+=ref==0.0
 return len(ra),zero
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--wheel-dir',required=True,type=P);ap.add_argument('--rustc',required=True,type=P);a=ap.parse_args()
 converter=P(__file__).resolve().parents[1]/'py2rust.py';env={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 with tempfile.TemporaryDirectory(prefix='aor-affine-') as td:
  d=P(td);ref=d/'reference';ref.mkdir();members=unpack_wheels(a.wheel_dir.resolve(),ref)
  init='import sys,importlib.metadata; sys.path.insert(0,'+repr(str(ref))+'); import affine; assert affine.__version__=="3.0.1" and importlib.metadata.version("attrs")=="26.1.0";'
  rng=random.Random(273);edge=[-1e6,1e6,-0.0,0.0,-1.,1.,-5e-324,5e-324,-1e-310,1e-310]
  # Exercise independent sign combinations; all zero offsets/coordinates are explicitly exhaustive.
  from itertools import product
  pairs=list(product((-0.0,0.0),repeat=4))+[(edge[i],edge[j],edge[(i+j)%len(edge)],edge[(i-j)%len(edge)]) for i in range(len(edge)) for j in range(len(edge))]
  pairs += [tuple(rng.uniform(-1e6,1e6) for _ in range(4)) for i in range(256)]
  # Modest batches; each source runs in both debug and opt.
  blocks=[POSITIVE]
  for i in range(0,len(pairs),16):
   rows=[]
   for j,(dx,dy,x,y) in enumerate(pairs[i:i+16]):
    op="@" if j%2 else "*"
    rows+= [f"t=A.translation({dx!r},{dy!r})",f"x,y=t{op}({x!r},{y!r})","print(x,y)"]
   blocks.append(HEAD+"\n".join(rows)+"\n")
  total=zeros=0;digest=hashlib.sha256()
  for i,source in enumerate(blocks):
   folder=d/f'pos{i}';folder.mkdir();path=folder/'test.py';path.write_text(source)
   py=run([sys.executable,'-I','-c',init+'exec(compile(open('+repr(str(path))+').read(),"synthetic","exec"))'],folder,env);ok(py)
   rust=folder/'test.rs';tr=run([sys.executable,'-I',converter,path,'-o',rust],folder);ok(tr)
   assert b'mod py_affine' in rust.read_bytes() and b'py_affine::Translation::new' in rust.read_bytes()
   path.unlink()
   for mode in ('debug','opt'):
    exe=folder/'test';built=run([a.rustc.resolve(),'--edition=2021','-Awarnings',*(['-O'] if mode=='opt' else []),rust,'-o',exe],folder,timeout=180);ok(built)
    got=run([exe],folder,env);ok(got);count,z=compare(got.stdout,py.stdout);total+=count;zeros+=z;digest.update(got.stdout);exe.unlink()
  for i,(statement,line) in enumerate(NEGATIVE):
   folder=d/f'neg{i}';folder.mkdir();src=folder/'test.py';src.write_text(HEAD+statement+'\n');rust=folder/'test.rs';got=run([sys.executable,'-I',converter,src,'-o',rust],folder)
   assert got.returncode!=0 and not rust.exists() and not (folder/'MUST_NOT_EXIST').exists(),(i,statement,got.stdout,got.stderr)
  print(f'PASS {members} pinned members, {len(blocks)} source blocks, {2*len(blocks)} Rust binaries, {total} projected pairs, {zeros} signed zero components, {len(NEGATIVE)} atomic rejects; stdout sha256 {digest.hexdigest()}')
if __name__=='__main__':main()
