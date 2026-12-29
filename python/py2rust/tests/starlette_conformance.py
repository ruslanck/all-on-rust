"""Pinned native PlainTextResponse HTTP ASGI events, exact synthetic local callbacks."""
import argparse,asyncio,hashlib,json,os,pathlib,random,stat,subprocess,sys,tempfile,zipfile
PINS={
 'starlette-1.6.0-py3-none-any.whl':'a86dd39d14bb45f85a3d18525215a9ef0cfd1f192ac793220e72598c90335f0c',
 'anyio-4.14.2-py3-none-any.whl':'9f505dda5ac9f0c8309b5e8bd445a8c2bf7246f3ce950121e45ea15bc41d1494',
 'typing_extensions-4.16.0-py3-none-any.whl':'481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8',
 'idna-3.22-py3-none-any.whl':'31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4',
}
HEAD='''import asyncio
from starlette.responses import PlainTextResponse
async def receive():
    raise RuntimeError("receive must not run")
async def send(message):
    print(message)
'''
SAMPLE=HEAD+'response = PlainTextResponse("ok")\nasyncio.run(response({"type":"http"},receive,send))\n'
EXPECTED=(b"{'type': 'http.response.start', 'status': 200, 'headers': [(b'content-length', b'2'), (b'content-type', b'text/plain; charset=utf-8')]}\n"
          b"{'type': 'http.response.body', 'body': b'ok'}\n")
RUN='asyncio.run(response({"type":"http"},receive,send))\n'
BASE=HEAD+'response = PlainTextResponse("ok")\n'
BAD=[
 SAMPLE+'print(response)\n', SAMPLE+'print(response.body)\n', SAMPLE+'response=PlainTextResponse("other")\n',SAMPLE+'another=response\n',
 SAMPLE+'response.status_code=201\n', SAMPLE+'response.set_cookie("demo","v")\n', SAMPLE+'assert False\n', SAMPLE+'open("MUST_NOT_EXIST","w")\n',
 BASE, SAMPLE+'unused=PlainTextResponse("unused")\n', SAMPLE+'asyncio.run(response({},receive,send))\n',
 SAMPLE.replace('"type":"http"','"type":"websocket"'), SAMPLE.replace('"type":"http"','"type":"http","path":"/"'),
 SAMPLE.replace('"type":"http"','"type":"http", **{}'),SAMPLE.replace('receive,send','send,receive'),SAMPLE.replace('receive,send','receive,print'),
 SAMPLE.replace('receive,send','receive=receive,send=send'),SAMPLE.replace('asyncio.run(response','asyncio.run(response').replace('receive,send))','receive,send),debug=True)'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse(b"ok")'), SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse(None)'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse()'), SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("a"+"b")'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse(content="ok")'), SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",201)'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",status_code=True)'),SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",status_code=99)'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",status_code=600)'),SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",status_code=200.0)'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",status_code=100+100)'),SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",headers={})'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",media_type="text/plain")'),SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("ok",background=None)'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse("\\ud800")'),SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse('+repr('a'*65537)+')'),
 SAMPLE.replace('PlainTextResponse("ok")','PlainTextResponse('+repr('🤖'*16385)+')'),
 SAMPLE.replace('print(message)','print(message["type"])'), SAMPLE.replace('print(message)','print(message,1)'),SAMPLE.replace('print(message)','print(message,end="")'),
 SAMPLE.replace('print(message)','print(message)\n    print(message)'),SAMPLE.replace('print(message)','print(message)\n    await asyncio.sleep(1)'),
 SAMPLE.replace('print(message)','print(message)\n    await asyncio.sleep(False)'),SAMPLE.replace('print(message)','await asyncio.sleep(0)'),
 SAMPLE.replace('print(message)','await asyncio.sleep(0)\n    await asyncio.sleep(0)\n    print(message)\n    await asyncio.sleep(0)'),
 SAMPLE.replace('print(message)','open("MUST_NOT_EXIST","w")'),SAMPLE.replace('raise RuntimeError("receive must not run")','print("unexpected")'),
 SAMPLE.replace('raise RuntimeError("receive must not run")','raise RuntimeError("different")'),SAMPLE.replace('def receive():','def receive(x):'),
 SAMPLE.replace('def send(message):','def send(message=None):'),SAMPLE.replace('def send(message):','def send(message: str):'),
 SAMPLE.replace('def send(message):','def send(message) -> None:'),SAMPLE.replace('def send(message):','def send(print):'),
 SAMPLE.replace('async def send','def send'),SAMPLE.replace('async def receive','@print\nasync def receive'),
 SAMPLE.replace('import asyncio','import asyncio as print'),SAMPLE.replace('import PlainTextResponse','import PlainTextResponse as print'),
 SAMPLE.replace('import asyncio','import asyncio\nimport math'), SAMPLE.replace('async def receive():','async def another():\n    pass\nasync def receive():'),
 SAMPLE.replace('response = PlainTextResponse','print = PlainTextResponse'), SAMPLE.replace('response = PlainTextResponse','__builtins__ = PlainTextResponse'),
 SAMPLE+RUN*32,HEAD+''.join(f'response{i}=PlainTextResponse("ok")\nasyncio.run(response{i}({{"type":"http"}},receive,send))\n' for i in range(17)),
 'from starlette.responses import HTMLResponse\n', 'import starlette\n','import starlette.responses\n','from starlette import responses\n',
 'from starlette.responses import PlainTextResponse\nprint(PlainTextResponse("ok"))\n',
]
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,cwd,env=None):return subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=180)

def cases():
 glyphs=['a','z','0',' ','\x00','\n','\r','\t','\'','"','\\','é','ы','你','🌲','\u0301','\u2028','\x7f']
 fixed=['','ok','Привет, Rust!','你好','🤖','é','e\u0301','quotes \'"\\','\x00\n\r\t\x7f','\x01\x08\x0b\x0c\x1f','\u2028\u2029', 'a'*65536,'🤖'*16384,'é'*32768]
 for status in range(100,600):yield status,fixed[status%len(fixed)] if status%len(fixed)<11 else 'ok'
 for status in [100,199,200,201,204,205,299,304,305,400,599]:
  for body in fixed:yield status,body
 rng=random.Random(292)
 for _ in range(600):yield rng.randint(100,599),''.join(rng.choices(glyphs,k=rng.randrange(129)))

def fixtures():
 yield SAMPLE
 yield SAMPLE.replace('import asyncio','from asyncio import run as invoke, sleep as checkpoint').replace('import PlainTextResponse','import PlainTextResponse as Response').replace('PlainTextResponse("ok")','Response("Привет, 🌲")').replace('asyncio.run(', 'invoke(').replace('print(message)','await checkpoint(0)\n    print(message)\n    await checkpoint(0)')
 yield SAMPLE.replace('raise RuntimeError("receive must not run")','pass')+RUN*31
 fixed=list(cases())
 rng=random.Random(9202)
 short=[(s,t) for s,t in fixed if len(t.encode())<1024]
 for group in range(12):
  head=HEAD if group%3==0 else HEAD.replace('print(message)','await asyncio.sleep(0)\n    print(message)' if group%3==1 else 'print(message)\n    await asyncio.sleep(0)')
  selected=rng.sample(short,12)
  for i,(status,body) in enumerate(selected):
   ctor=f'PlainTextResponse({body!r},status_code={status})'
   if i%2:head+=f'asyncio.run({ctor}({{"type":"http"}},receive,send))\n'
   else:head+=f'r{i}={ctor}\nasyncio.run(r{i}({{"type":"http"}},receive,send))\n'
  yield head
 for status,body in [(100,'ok'),(199,'é'),(200,'a'*65536),(204,'🤖'*16384),(304,'é'*32768),(599,'\x00\r\n\t\'"\\')]:
  yield HEAD+f'asyncio.run(PlainTextResponse({body!r},status_code={status})({{"type":"http"}}, receive, send))\n'

DIRECT='''mod py_rt {pub type Pos=(usize,usize); pub fn fail(_p:Pos,m:&str)->! {eprintln!("{}",m);std::process::exit(1)}}
mod py_bytes {include!("BYTES");}
mod py_asyncio {include!("ASYNCIO");}
mod py_starlette {include!("STARLETTE");}
use py_starlette::*;
async fn never_receive(){panic!("receive called")}
async fn send(event:Event){py_asyncio::sleep_zero().await;println!("{}",event.text());py_asyncio::sleep_zero().await;}
fn main(){
 let args:Vec<_>=std::env::args().collect();let p=(1,1);
 if args.len()>1 {match args[1].as_str(){"size"=>{let _=PlainTextResponse::new(&"a".repeat(65537),200,p);},"low"=>{let _=PlainTextResponse::new("",99,p);},"high"=>{let _=PlainTextResponse::new("",600,p);},_=>panic!()};return;}
 let mut data=include_bytes!("DATA").as_slice();
 while !data.is_empty(){let status=u16::from_be_bytes(data[..2].try_into().unwrap());let n=u32::from_be_bytes(data[2..6].try_into().unwrap()) as usize;
  let body=std::str::from_utf8(&data[6..6+n]).unwrap();data=&data[6+n..];
  let response=PlainTextResponse::new(body,status as i128,p);py_asyncio::run(response.dispatch(never_receive,send));
 }
}
'''

async def reference(cases):
 from starlette.responses import PlainTextResponse
 result=bytearray();payload=bytearray();bodybytes=0
 for status,body in cases:
  x=body.encode();bodybytes+=len(x);payload+=status.to_bytes(2,'big')+len(x).to_bytes(4,'big')+x
  events=[]
  async def receive():raise AssertionError('receive unexpectedly called')
  async def send(e):await asyncio.sleep(0);events.append(e);await asyncio.sleep(0)
  got=await PlainTextResponse(body,status_code=status)({'type':'http'},receive,send)
  assert got is None and len(events)==2
  headers=[]
  if status>=200 and status not in (204,304):headers.append((b'content-length',str(len(x)).encode()))
  headers.append((b'content-type',b'text/plain; charset=utf-8'))
  assert events==[{'type':'http.response.start','status':status,'headers':headers},{'type':'http.response.body','body':x}]
  result.extend(''.join(repr(e)+'\n' for e in events).encode())
 return bytes(payload),bytes(result),bodybytes

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--wheel-dir',required=True,type=pathlib.Path);parser.add_argument('--rustc',required=True,type=pathlib.Path);args=parser.parse_args()
 converter=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=args.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-starlette-') as name:
  d=pathlib.Path(name);ref=d/'reference';ref.mkdir();members=0
  for fname,digest in PINS.items():
   f=args.wheel_dir/fname;assert sha(f.read_bytes())==digest
   with zipfile.ZipFile(f) as z:
    assert not z.testzip()
    for m in z.infolist():
     assert not pathlib.PurePosixPath(m.filename).is_absolute() and '..' not in pathlib.PurePosixPath(m.filename).parts
     if m.is_dir():continue
     assert not stat.S_ISLNK(m.external_attr>>16)
     target=ref/m.filename;assert not target.exists();target.parent.mkdir(parents=True,exist_ok=True)
     payload=z.read(m);target.write_bytes(payload);assert target.read_bytes()==payload;members+=1
  assert members==113
  sys.path.insert(0,str(ref))
  import starlette,starlette.responses,anyio,idna,typing_extensions
  assert starlette.__version__=='1.6.0' and all(str(ref) in m.__file__ for m in (starlette,starlette.responses,anyio,idna,typing_extensions))
  output=bytearray();count=0;execenv={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  p=d/'case.py';rs=d/'case.rs';bin=d/'case'
  for src in fixtures():
   count+=1;p.write_text(src)
   reference_run=run([sys.executable,'-I','-S','-c','import sys,runpy;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name="__main__")',ref,p],d)
   assert reference_run.returncode==0 and not reference_run.stderr,reference_run.stderr
   output+=reference_run.stdout
   code=run([sys.executable,'-I',converter,p,'-o',rs],d);assert code.returncode==0,(src[:300],code.stderr)
   assert b'mod py_starlette' in rs.read_bytes() and b'py_starlette_send' in rs.read_bytes()
   for flags in ([],['-O']):
    comp=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',bin],d);assert comp.returncode==0,comp.stderr
    actual=run([bin],d,execenv);assert actual.returncode==0 and not actual.stderr and actual.stdout==reference_run.stdout,(src[:300],actual.stdout[:200],actual.stderr[:200],reference_run.stdout[:200])
  for src in BAD:
   p=d/'bad.py';p.write_text(src);rs=d/'bad.rs'
   for mode in ('stdout','fresh','old'):
    if rs.exists():rs.unlink()
    if mode=='old':rs.write_bytes(b'// keep\n')
    cmd=[sys.executable,'-I',converter,p]+([] if mode=='stdout' else ['-o',rs])
    actual=run(cmd,d);assert actual.returncode!=0 and actual.stdout==b'' and not (d/'MUST_NOT_EXIST').exists(),(src[:200],mode,actual.stdout[:100],actual.stderr[:100])
    assert b'Traceback' not in actual.stderr,(src[:200],actual.stderr[:200])
    if mode=='old':assert rs.read_bytes()==b'// keep\n'
    else:assert not rs.exists()
  p=d/'inert.py';p.write_text('print(1)\n');a=run([sys.executable,'-I',converter,p],d)
  for imp in ('from starlette.responses import PlainTextResponse','from starlette.responses import PlainTextResponse as P'):
   p.write_text(imp+'\nprint(1)\n');b=run([sys.executable,'-I',converter,p],d);assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_starlette' not in b.stdout
  allcases=list(cases());data,expected,bodybytes=asyncio.run(reference(allcases));(d/'fixtures.bin').write_bytes(data)
  direct=d/'direct.rs';s=DIRECT
  for short,full in [('BYTES',converter.parent/'native/bytes.rs'),('ASYNCIO',converter.parent/'native/asyncio.rs'),('STARLETTE',converter.parent/'native/starlette.rs'),('DATA',d/'fixtures.bin')]:s=s.replace('"'+short+'"',json.dumps(str(full)))
  direct.write_text(s)
  for flags in ([],['-O']):
   comp=run([rustc,'--edition=2021','-Awarnings',*flags,direct,'-o',bin],d);assert comp.returncode==0,comp.stderr
   actual=run([bin],d,execenv);assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,(actual.stderr,sha(actual.stdout),sha(expected))
   for guard in ('size','low','high'):
    actual=run([bin,guard],d,execenv);assert actual.returncode==1 and not actual.stdout and actual.stderr==b'ValueError: Starlette response outside supported text/status bounds\n',actual
  print(f'{len(allcases)} actual native response dispatches/mode, {len(allcases)*2} exact events, {bodybytes} UTF-8 bytes, {len(expected)} output bytes, SHA256 {sha(expected)}, 3 bounds/mode')
  print(f'{count} source workflows, {count*2} actual debug/opt binaries, {len(output.splitlines())} stdout events, {len(output)} bytes, SHA256 {sha(output)}, {len(BAD)*3} atomics, 2 inert imports, {members} pinned members')
if __name__=='__main__':main()
