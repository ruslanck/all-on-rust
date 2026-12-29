#!/usr/bin/env python3
"""Local FastAPI differential conformance with pinned wheels; no sockets/server."""
import argparse,hashlib,pathlib,random,subprocess,sys,tempfile,zipfile,stat,json
PINS={'fastapi-0.141.1-py3-none-any.whl': 'bfb91aa2d334c61cb35ba9a116fc123b3d3df31640b801cf57a7a78ec3f603b3', 'starlette-1.6.0-py3-none-any.whl': 'a86dd39d14bb45f85a3d18525215a9ef0cfd1f192ac793220e72598c90335f0c', 'anyio-4.14.2-py3-none-any.whl': '9f505dda5ac9f0c8309b5e8bd445a8c2bf7246f3ce950121e45ea15bc41d1494', 'typing_extensions-4.16.0-py3-none-any.whl': '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8', 'idna-3.22-py3-none-any.whl': '31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4', 'pydantic-2.14.4-py3-none-any.whl': '653a2ad9f6d8858529c77c72717d0ea991d6c6837fe683246b2f4b2bbfc3fadc', 'pydantic_core-2.50.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl': '470bbc2495367f60d3ca849a8039e4c164701d10637e7743f4427d92651bdb6d', 'typing_inspection-0.4.5-py3-none-any.whl': 'bc210535442b39e1bf2805e0c7a17dfd6a4ace760c84c7f7d16245d23a6b1c39', 'annotated_types-0.9.0-py3-none-any.whl': 'aaec44242fa1ca64010f6ee8b9f5c19108ad9d0ffed1bdf51a6676c639261ed0', 'annotated_doc-0.0.7-py3-none-any.whl': '6bc31bbbec6dfaaedc1676dbc11dbda96fe22a2b5c400e9ebad113fec44a9dc6'}
TEMPLATE='''import asyncio
from fastapi import FastAPI
app = FastAPI()
@app.get('/hello')
async def hello():
    return DICT
async def receive():
    raise RuntimeError("receive must not run")
async def send(message):
    await asyncio.sleep(0)
    print(message)
    await asyncio.sleep(0)
asyncio.run(app({'type':'http','method':'GET','path':'/hello','headers':[],'query_string':b''}, receive, send))
'''
def source(d):return TEMPLATE.replace("DICT",repr(d))
SAMPLE=source({'hello':'мир','x':True,'y':None,'z':-5})
EXPECTED=b"{'type': 'http.response.start', 'status': 200, 'headers': [(b'content-length', b'43'), (b'content-type', b'application/json')]}\n"+b"{'type': 'http.response.body', 'body': b'{\"hello\":\"\\xd0\\xbc\\xd0\\xb8\\xd1\\x80\",\"x\":true,\"y\":null,\"z\":-5}'}\n"
FILTERED=source({'_sa_instance_state':'state','_sa':1,'_safe':True,'_s':2,'SA':3,'normal':None})
FILTERED_EXPECTED=b"{'type': 'http.response.start', 'status': 200, 'headers': [(b'content-length', b'29'), (b'content-type', b'application/json')]}\n"+b"{'type': 'http.response.body', 'body': b'{\"_s\":2,\"SA\":3,\"normal\":null}'}\n"
BAD=[
 SAMPLE.replace("app = FastAPI()","app = FastAPI(debug=True)"),
 SAMPLE.replace("@app.get('/hello')","@app.post('/hello')"),
 SAMPLE.replace("@app.get('/hello')","@app.get('/world')"),
 SAMPLE.replace("async def hello():","async def hello(x):"),
 SAMPLE.replace("async def hello():","def hello():"),
 SAMPLE.replace("return {'hello':","return {'hello':open('MUST_NOT_EXIST','w'), 'a':"),
 source({'x':1.5}),source({'x':[1]}),source({3:'a'}),source({'x':2**63}),source({'x':-(2**63)-1}),
 source({'x':'a'*4097}),source({'a'*257:'x'}),source({str(i):i for i in range(33)}),
 source({'a':'a'*4096,'b':'b'*4096,'c':'c'}),
 SAMPLE.replace("'x': True","'x': True, 'x': False"),
 SAMPLE.replace("print(message)","print(open('MUST_NOT_EXIST','w'))"),
 SAMPLE.replace("await asyncio.sleep(0)","await asyncio.sleep(1)"),
 SAMPLE.replace("raise RuntimeError(\"receive must not run\")","print('unexpected')"),
 SAMPLE.replace("'method':'GET'","'method':'POST'"),
 SAMPLE.replace("'path':'/hello'","'path':'/world'"),
 SAMPLE.replace("'headers':[]","'headers':[(b'x',b'y')]"),
 SAMPLE.replace("'query_string':b''","'query_string':b'x=1'"),
 SAMPLE+"print(1)\n",SAMPLE.replace("import asyncio","import os\nimport asyncio"),
 SAMPLE.replace("return {'hello':","return {'hello':"), # removed below
 "from fastapi import FastAPI\nFastAPI()\n","import fastapi\nfastapi.FastAPI()\n",
 SAMPLE.replace("from fastapi import FastAPI","from fastapi import *"),
 SAMPLE.replace("async def send(message):","async def send(message,other):"),
 SAMPLE.replace("print(message)","print(message['type'])"),
 SAMPLE.replace("return ","x=1\n    return ",1),
]
BAD=[x for x in BAD if x!=SAMPLE]
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,cwd,env=None):return subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=120)
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--reference",required=True);ap.add_argument("--converter",required=True);ap.add_argument("--rustc",required=True);a=ap.parse_args()
 ref=pathlib.Path(a.reference).resolve();conv=pathlib.Path(a.converter).resolve();rustc=pathlib.Path(a.rustc).resolve()
 with tempfile.TemporaryDirectory(prefix="fastapi-conformance-") as temp:
  d=pathlib.Path(temp);site=d/'site';site.mkdir();members=0
  for fname,digest in PINS.items():
   p=ref/fname;assert sha(p.read_bytes())==digest
   with zipfile.ZipFile(p) as z:
    assert not z.testzip()
    for i in z.infolist():
     q=pathlib.PurePosixPath(i.filename);assert not q.is_absolute() and '..' not in q.parts and not stat.S_ISLNK(i.external_attr>>16)
     if not i.is_dir():
      f=site/i.filename;f.parent.mkdir(parents=True,exist_ok=True);data=z.read(i);assert not f.exists();f.write_bytes(data);members+=1
  assert members==321
  # Only test-generated synthetic code, actual wheel imported; block DNS and outbound socket methods.
  launch='import sys,runpy,socket;sys.path.insert(0,sys.argv[1]);import fastapi;assert fastapi.__version__=="0.141.1" and fastapi.__file__.startswith(sys.argv[1]+"/");\ndef forbidden(*a,**k): raise AssertionError("network forbidden")\nsocket.getaddrinfo=forbidden;socket.create_connection=forbidden;socket.socket.connect=forbidden;socket.socket.connect_ex=forbidden\nrunpy.run_path(sys.argv[2],run_name="__main__")'
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  fixtures=[SAMPLE,source({}),source({'_sa_instance_state':'state','_sa':1,'_safe':True,'_s':2,'SA':3,'normal':None}),source({'_sa':None,'_safe':'x'}), source({'_sa':0,'keep':1,'_saf':2,'_SA':False,'z':3,'_sa_end':4}),source({'':'','a"':'b\\','ctrl':'\x00\x08\x0c\n\r\t\x1f\x7f','unicode':'🤖你好é\u2028\u2029'}),source({'min':-(2**63),'max':2**63-1,'zero':0,'booleans':False,'null':None}),source({str(i):i for i in range(32)}),source({'k'*256:'a'*4096,'β':'🤖'*959}),source({'a':'a'*4095,'b':'b'*4095}),source({'x':None}).replace("FastAPI\n","FastAPI as F\n").replace("app = FastAPI()","app = F()")]
  rng=random.Random(293)
  pool=['x','a','\n','\t','\x00','\x1f','\x7f','"',"'",'\\','Ω','é','你','🌲','\u2028','\u2029']
  for i in range(12):
   v={f'{j}'+''.join(rng.choices(pool,k=rng.randrange(8))):rng.choice([None,True,False,rng.randrange(-(2**63),2**63),''.join(rng.choices(pool,k=rng.randrange(40)))]) for j in range(rng.randrange(1,17))}
   fixtures.append(source(v))
  fixtures.append(source({'x':'repeat'})+"asyncio.run(app({'type':'http','method':'GET','path':'/hello','headers':[],'query_string':b''}, receive, send))\n")
  p=d/'sample.py';rs=d/'sample.rs';bin=d/'sample';out=b''
  for src in fixtures:
   p.write_text(src);refdata=run([sys.executable,'-I','-c',launch,site,p],d)
   assert refdata.returncode==0 and not refdata.stderr,(src,refdata)
   if src==SAMPLE:assert refdata.stdout==EXPECTED,(refdata.stdout,EXPECTED)
   if src==FILTERED:assert refdata.stdout==FILTERED_EXPECTED,(refdata.stdout,FILTERED_EXPECTED)
   out+=refdata.stdout
   c=run([sys.executable,'-I',conv,p,'-o',rs],d);assert c.returncode==0 and b'mod py_fastapi' in rs.read_bytes(),(src,c.stderr)
   for flags in ([],['-O']):
    comp=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',bin],d);assert comp.returncode==0,comp.stderr
    got=run([bin],d,env);assert got.returncode==0 and not got.stderr and got.stdout==refdata.stdout,(src,got,refdata)
  for src in BAD:
   p.write_text(src)
   for mode in ('stdout','fresh','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    c=run([sys.executable,'-I',conv,p]+([] if mode=='stdout' else ['-o',rs]),d)
    assert c.returncode!=0 and not c.stdout and not (d/'MUST_NOT_EXIST').exists(),(src,mode,c)
    if mode=='old':assert rs.read_bytes()==b'// keep\n'
    else:assert not rs.exists()
  print(f"{len(fixtures)} actual FastAPI workflows, {len(fixtures)*2} Rust debug/opt binaries, {len(out.splitlines())} events, {len(out)} bytes SHA256 {sha(out)}, {len(BAD)*3} atomics, {members} pinned files")
if __name__=="__main__":main()
