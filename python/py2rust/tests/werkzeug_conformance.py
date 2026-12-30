#!/usr/bin/env python3
"""Pinned local Werkzeug MultiDict.getlist differential tests (no network)."""
import argparse,hashlib,pathlib as P,random,subprocess as sp,sys,tempfile,zipfile,json,os
PINS={
'werkzeug-3.1.9-py3-none-any.whl':'6392e50c78460ba618e5b21f08a71f59c99ce99cdc6cf6e3dd7e6ccca8754fab',
'markupsafe-3.0.3-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl':'d6dd0be5b5b189d31db7cda48b91d7e0a9795f31430b7f271219ab30f1d3ac9d'}
HEAD='import werkzeug.datastructures\nimport werkzeug.datastructures as D\nfrom werkzeug import datastructures as O\nfrom werkzeug.datastructures import MultiDict as M\n'
NAMES=['werkzeug.datastructures.MultiDict','D.MultiDict','O.MultiDict','M']
SAMPLE=HEAD+'print(M([("x",1),("X",9),("x",-2)]).getlist("x"))\nprint(D.MultiDict([]).getlist("x"))\nprint(O.MultiDict([("",-170141183460469231731687303715884105728),("",170141183460469231731687303715884105727)]).getlist(""))\nprint(werkzeug.datastructures.MultiDict([("ёж 🐍",7)]).getlist("ёж 🐍"))\n'
EXPECTED=b'[1, -2]\n[]\n[-170141183460469231731687303715884105728, 170141183460469231731687303715884105727]\n[7]\n'
BAD=[HEAD+x+'\n' for x in [
'print(M())','print(M([]))','print(M().getlist("a"))','print(M(mapping=[]).getlist("a"))','print(M({}).getlist("a"))',
'print(M([]).getlist())','print(M([]).getlist(key="a"))','print(M([]).getlist("a",int))','print(M([]).getlist("a",type=int))',
'print(M([]).get("a"))','print(M([]).getlist(1))','print(M([]).getlist(True))','print(M([]).getlist(*["a"]))',
'print(M([("a",True)]).getlist("a"))','print(M([("a",1.0)]).getlist("a"))','print(M([("a",2**3)]).getlist("a"))',
'print(M([("a",170141183460469231731687303715884105728)]).getlist("a"))',
'print(M([("a",-170141183460469231731687303715884105729)]).getlist("a"))',
'print(M([("a",--1)]).getlist("a"))','print(M([(1,2)]).getlist("a"))','print(M([("a",)]).getlist("a"))',
'print(M([("a",1,2)]).getlist("a"))','print(M([("a",open("MUST_NOT_EXIST","w"))]).getlist("a"))',
'print(M([("a",1)]).getlist(open("MUST_NOT_EXIST","w")))',
'a="a"\nprint(M([("a",1)]).getlist(a))','pairs=[1]\nprint(M(pairs).getlist("a"))','m=M([])\nprint(m.getlist("a"))',
'print(M([]).items())','print(M([]).getlist("a"*2))','print(M([("a"*2,1)]).getlist("a"))',
'def f()->None:\n    print(M([]).getlist("a"))\nf()',
'print(M([]).getlist('+repr('a'*257)+'))','print(M([('+repr('я'*129)+',1)]).getlist("a"))',
'print(M([]).getlist("\\ud800"))','print(M([("\\udfff",1)]).getlist(""))',
'print(M('+repr([('a',1)]*4097)+').getlist("a"))']]
BAD += ['from werkzeug.datastructures import *\n','from werkzeug.datastructures import ImmutableMultiDict\n','from werkzeug import MultiDict\n','import werkzeug\nprint(werkzeug.datastructures.MultiDict([]).getlist("a"))\n','from werkzeug.datastructures import MultiDict as print\n']
def run(cmd,cwd,env=None):
 return sp.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=120)
def main():
 p=argparse.ArgumentParser();p.add_argument('--converter',required=True,type=P.Path);p.add_argument('--rustc',required=True,type=P.Path);p.add_argument('--reference',required=True,type=P.Path);a=p.parse_args()
 converter=a.converter.resolve();rustc=a.rustc.resolve();ref=a.reference.resolve()
 members=0
 for name,h in PINS.items():
  wheel=ref/name;assert hashlib.sha256(wheel.read_bytes()).hexdigest()==h
  with zipfile.ZipFile(wheel) as z:
   assert z.testzip() is None
   for entry in z.infolist():
    if entry.is_dir():continue
    assert (ref/'site'/entry.filename).read_bytes()==z.read(entry);members+=1
 assert members==74
 with tempfile.TemporaryDirectory(prefix='werkzeug-conformance-') as tmp:
  d=P.Path(tmp);src=d/'test.py';rs=d/'test.rs';exe=d/'test'
  launcher='import runpy,sys,importlib.metadata,socket;sys.path.insert(0,sys.argv[1]);import werkzeug,markupsafe;assert werkzeug.__file__.startswith(sys.argv[1]+"/") and markupsafe.__file__.startswith(sys.argv[1]+"/");assert importlib.metadata.version("werkzeug")=="3.1.9" and importlib.metadata.version("markupsafe")=="3.0.3";socket.socket=lambda *a,**k:(_ for _ in ()).throw(AssertionError("network forbidden"));runpy.run_path(sys.argv[2],run_name="__main__")'
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  rng=random.Random(295)
  keys=['','a','A','a\x00b','\n','\t','\\\"',"'",'ё','🐍','x'*256,'я'*128,'𐀀'*64,'e\u0301','é','\U0010ffff']
  def fixtures():
   for n in list(range(65))+[127,128,255,256,1024,4096]:
    pairs=[(rng.choice(keys),rng.choice([-(1<<127),(1<<127)-1,0,rng.randrange(-(1<<127),1<<127)])) for j in range(n)]
    for key in [rng.choice(keys),'MISSING']:
     yield pairs,key
  cases=list(fixtures())
  sources=[SAMPLE]
  for i in range(0,len(cases),12):
   b=cases[i:i+12]
   sources.append(HEAD+''.join(f'print({NAMES[(i+j)%4]}({pairs!r}).getlist({key!r}))\n' for j,(pairs,key) in enumerate(b)))
  # Fresh copied results: use supported list mutation, never modify the dictionary.
  sources.append(HEAD+'from heapq import heappush\na=M([("a",1),("a",2)]).getlist("a")\nb=M([("a",1),("a",2)]).getlist("a")\nheappush(a,3)\nprint(a,b)\n')
  all_out=bytearray()
  for s in sources:
   src.write_text(s);r=run([sys.executable,'-I','-c',launcher,ref/'site',src],d);assert r.returncode==0 and not r.stderr,r
   all_out.extend(r.stdout)
   c=run([sys.executable,'-I',converter,src,'-o',rs],d);assert c.returncode==0,c.stderr
   assert b'py_werkzeug::getlist' in rs.read_bytes()
   for flags in ([],['-O']):
    c=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',exe],d);assert c.returncode==0,c.stderr
    q=run([exe],d,env);assert q.returncode==0 and not q.stderr and q.stdout==r.stdout,(q.stdout,r.stdout,q.stderr)
  for s in BAD:
   src.write_text(s)
   for mode in ('stdout','fresh','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    c=run([sys.executable,'-I',converter,src]+([] if mode=='stdout' else ['-o',rs]),d)
    assert c.returncode!=0 and not c.stdout and not(d/'MUST_NOT_EXIST').exists(),(s,c)
    assert rs.read_bytes()==b'// keep\n' if mode=='old' else not rs.exists()
  print(len(cases),'actual pairs/key workflows',len(sources)*2,'native bins',len(all_out.splitlines()),'stdout lines',len(all_out),'B sha',hashlib.sha256(all_out).hexdigest(),len(BAD)*3,'atomic rejects',members,'pinned members')
if __name__=='__main__':main()
