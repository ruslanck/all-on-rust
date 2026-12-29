"""Pinned Flask test_client reference for bounded local static GET routes."""
import argparse,hashlib,json,pathlib,random,stat,subprocess,sys,tempfile,zipfile
PINS={
 'flask-3.1.3-py3-none-any.whl':'f4bcbefc124291925f1a26446da31a5178f9483862233b23c0c96a20701f670c',
 'werkzeug-3.1.9-py3-none-any.whl':'6392e50c78460ba618e5b21f08a71f59c99ce99cdc6cf6e3dd7e6ccca8754fab',
 'jinja2-3.1.6-py3-none-any.whl':'85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67',
 'markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl':'8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581',
 'itsdangerous-2.2.0-py3-none-any.whl':'c6242fc49e35958c8b15141343aa660db5fc54d4f13a1db01a3f5891b98700ef',
 'click-8.5.1-py3-none-any.whl':'8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37',
 'blinker-1.9.0-py3-none-any.whl':'ba0efaa9080b619ff2f3459d1d500c57bddea4a6b424b60a91141db6fd2f08bc',
}
HEAD='from flask import Flask\napp = Flask(__name__)\n@app.get("/hello")\ndef hello():\n    return "ok"\nclient = app.test_client()\nresponse = client.get("/hello")\n'
PRINT='print(response.status_code)\nprint(response.status)\nprint(response.headers["Content-Type"])\nprint(response.headers["Content-Length"])\nprint(response.get_data(as_text=True))\n'
SAMPLE=HEAD+PRINT
EXPECTED=b'200\n200 OK\ntext/html; charset=utf-8\n2\nok\n'
BAD=[
 SAMPLE+'print(response)\n', SAMPLE+'print(response.data)\n',SAMPLE+'app.run()\n',SAMPLE+'open("MUST_NOT_EXIST","w")\n',
 SAMPLE.replace('from flask import Flask','from flask import Flask, request'), SAMPLE.replace('from flask import Flask','from flask import *'),
 SAMPLE.replace('from flask import Flask','from flask import Flask as print'), SAMPLE.replace('from flask import Flask','import os\nfrom flask import Flask'),
 SAMPLE.replace('Flask(__name__)','Flask("demo")'), SAMPLE.replace('Flask(__name__)','Flask(__name__,static_folder=None)'),
 SAMPLE.replace('@app.get','@app.post'), SAMPLE.replace('@app.get("/hello")','@app.get("/hello",endpoint="x")'),
 SAMPLE.replace('@app.get("/hello")','@app.get("<path:name>")'), SAMPLE.replace('/hello','/static'), SAMPLE.replace('/hello','/a/b'),
 SAMPLE.replace('/hello','/a/'), SAMPLE.replace('/hello','/x?y=1'), SAMPLE.replace('/hello','/é'),SAMPLE.replace('/hello','/a.b'),
 SAMPLE.replace('/hello','/..'),SAMPLE.replace('/hello','/-x'),SAMPLE.replace('/hello','/'+'a'*64),
 SAMPLE.replace('def hello():','def hello(name):'),SAMPLE.replace('def hello():','def hello(name="ok"):'),SAMPLE.replace('def hello():','def hello()->str:'),
 SAMPLE.replace('def hello():','async def hello():'),SAMPLE.replace('def hello():','def print():'), SAMPLE.replace('def hello():','def static():'),
 SAMPLE.replace('return "ok"','return b"ok"'),SAMPLE.replace('return "ok"','return "ok", 201'),SAMPLE.replace('return "ok"','return {"hello":"ok"}'),
 SAMPLE.replace('return "ok"','return "o"+"k"'),SAMPLE.replace('return "ok"','return "\\ud800"'),
 SAMPLE.replace('return "ok"','return '+repr('a'*65537)), SAMPLE.replace('return "ok"','return '+repr('🤖'*16385)),
 SAMPLE.replace('return "ok"','open("MUST_NOT_EXIST","w")\n    return "ok"'),
 SAMPLE.replace('client = app.test_client()','client=app.test_client(use_cookies=False)'), SAMPLE.replace('client.get("/hello")','client.post("/hello")'),
 SAMPLE.replace('client.get("/hello")','client.get("/missing")'),SAMPLE.replace('client.get("/hello")','client.get("/hello",follow_redirects=True)'),
 SAMPLE.replace('client.get("/hello")','client.get("/hello",headers={})'), SAMPLE.replace('client.get("/hello")','client.get("/"+"hello")'),
 SAMPLE.replace('response.status_code','response.status_code + 1'), SAMPLE.replace('response.status','response.is_json'),
 SAMPLE.replace('response.headers["Content-Type"]','response.headers.get("Content-Type")'),SAMPLE.replace('response.headers["Content-Type"]','response.headers["Server"]'),
 SAMPLE.replace('get_data(as_text=True)','get_data()'), SAMPLE.replace('get_data(as_text=True)','get_data(as_text=1)'),SAMPLE.replace('get_data(as_text=True)','get_data(as_text=False)'),
 SAMPLE.replace('print(response.status_code)','print(response.status_code,end="")'), SAMPLE.replace('print(response.status_code)','print(response.status_code, response.status)'),
 SAMPLE.replace('response = client.get','app = client.get'),SAMPLE.replace('client = app.test_client()','hello = app.test_client()'),
 SAMPLE.replace('app = Flask','__builtins__ = Flask'),HEAD, SAMPLE+'unused=client.get("/hello")\n',
 SAMPLE.replace('client = app.test_client()','@app.get("/hello")\ndef duplicate():\n    return "different"\nclient = app.test_client()'),
 SAMPLE.replace('client = app.test_client()','@app.get("/other")\ndef other():\n    return "unused"\nclient = app.test_client()'),
 SAMPLE+'print(response.status_code)\n'*60,
 SAMPLE+''.join(f'response{i}=client.get("/hello")\nprint(response{i}.status_code)\n' for i in range(16)),
 'import flask\nflask.Flask(__name__)\n','from flask import Flask\nFlask(__name__)\n','import flask\nprint(flask)\n',
]

def sha(x):return hashlib.sha256(x).hexdigest()
def run(cmd,cwd=None,env=None):return subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=120)

def workflows():
 yield SAMPLE
 yield SAMPLE.replace('from flask import Flask','import flask as f').replace('Flask(__name__)','f.Flask(__name__)').replace('Content-Type','cOnTeNt-TyPe').replace('Content-Length','content-length')
 yield SAMPLE.replace('import Flask','import Flask as F').replace('Flask(__name__)','F(__name__)').replace('/hello','/').replace('return "ok"','return ""')
 rng=random.Random(294);glyphs=['a','Z','\r','\n','\x00','\t','\'','"','\\','汉','ё','Ї','🤖','\u200d','\u2028','\U0010ffff']
 for n in range(1,9):
  src='from flask import Flask\napp=Flask(__name__)\n';paths=[]
  for i in range(n):
   path='/' if i==0 else '/P'+'a'*(i*8)+(str(i));paths.append(path)
   body=''.join(rng.choices(glyphs,k=rng.randrange(200)))
   src+=f'@app.get({path!r})\ndef route{i}():\n    return {body!r}\n'
  src+='client=app.test_client()\n'
  for i,path in enumerate(reversed(paths*2)):
   src+=f'rs{i}=client.get({path!r})\n'+PRINT.replace('response',f'rs{i}') if n<6 else f'rs{i}=client.get({path!r})\nprint(rs{i}.status_code)\nprint(rs{i}.headers["Content-Length"])\nprint(rs{i}.get_data(as_text=True))\n'
  yield src
 for b in ['a'*65536,'é'*32768,'🤖'*16384,'\x00\r\n\t','Привет, Rust!']:
  yield SAMPLE.replace('return "ok"','return '+repr(b))

def bodycases():
 rng=random.Random(2026294);glyphs=['a','é','汉','ё','🤖','\x00','\t','\r','\n','\u2028','\u200d','\'','"','\\','\x7f','\U0010ffff']
 yield from ['',*glyphs,'a'*65536,'é'*32768,'🤖'*16384,'a'*65535,'🤖'*16383+'abc']
 for _ in range(550):yield ''.join(rng.choices(glyphs,k=rng.randrange(0,512)))

DIRECT='''mod py_rt {pub type Pos=(usize,usize); pub fn fail(_p:Pos,m:&str)->! {eprintln!("{}",m);std::process::exit(1)}}
mod py_flask {include!("FLASK");}
use py_flask::*;
fn handler()->&'static str{"ok"}
fn main(){
 let args:Vec<_>=std::env::args().collect();let p=(1,1);
 if args.len()>1 {match args[1].as_str(){
 "size"=>{let _=Response::from_text(&"a".repeat(65537),p);},
 "path"=>{LocalApp::new().register_get("/a/b",handler,p);},
 "duplicate"=>{let mut a=LocalApp::new();a.register_get("/hello",handler,p);a.register_get("/hello",handler,p);},
 "limit"=>{let mut a=LocalApp::new();for i in 0..9{a.register_get(&format!("/p{}",i),handler,p);}},
 "empty"=>{let a=LocalApp::new();let _=a.test_client(p);},
 "missing"=>{let mut a=LocalApp::new();a.register_get("/hello",handler,p);let _=a.test_client(p).get("/other",p);},
 "header"=>{let r=Response::from_text("",p);let _=r.header("Server",p);}, _=>panic!()};return;}
 let mut data=include_bytes!("DATA").as_slice();
 while !data.is_empty(){let n=u32::from_be_bytes(data[..4].try_into().unwrap()) as usize;
  let body=std::str::from_utf8(&data[4..4+n]).unwrap();data=&data[4+n..];
  let r=Response::from_text(body,p);
  println!("{}\\n{}\\n{}\\n{}\\n{}",r.status_code(),r.status(),r.header("cOnTeNt-tYpE",p),r.header("CONTENT-LENGTH",p),r.get_data_as_text());
 }
}
'''

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--wheel-dir',required=True,type=pathlib.Path);parser.add_argument('--rustc',required=True,type=pathlib.Path);args=parser.parse_args()
 converter=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=args.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-flask-') as name:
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
  assert members==179
  sys.path.insert(0,str(ref))
  from flask import Flask
  from importlib.metadata import version
  assert version('flask')=='3.1.3' and str(ref) in sys.modules['flask'].__file__
  import socket
  def forbidden(*a,**k):raise AssertionError('network forbidden')
  socket.socket=socket.create_connection=socket.getaddrinfo=forbidden
  # Direct reference uses the actual registered static route and test client.
  bodies=list(bodycases());payload=bytearray();expected=bytearray()
  for body in bodies:
   app=Flask(__name__);app.get('/hello')(lambda body=body:body)
   r=app.test_client().get('/hello');b=body.encode();payload+=len(b).to_bytes(4,'big')+b
   assert r.status_code==200 and r.status=='200 OK' and r.get_data()==b and r.headers.to_wsgi_list()==[('Content-Type','text/html; charset=utf-8'),('Content-Length',str(len(b)))]
   expected+=f'{r.status_code}\n{r.status}\n{r.headers["Content-Type"]}\n{r.headers["Content-Length"]}\n{r.get_data(as_text=True)}\n'.encode()
  data=d/'payload.bin';data.write_bytes(payload)
  direct=d/'direct.rs';direct.write_text(DIRECT.replace('"FLASK"',json.dumps(str(converter.parent/'native/flask.rs'))).replace('"DATA"',json.dumps(str(data))))
  binary=d/'binary';env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  guards={'size':'ValueError: Flask UTF-8 body exceeds 65536 bytes','path':'ValueError: Flask requires a bounded simple GET route','duplicate':'ValueError: Flask requires 1..8 distinct routes','limit':'ValueError: Flask requires 1..8 distinct routes','empty':'ValueError: Flask test client requires a registered route','missing':'ValueError: Flask test client requires an existing registered GET route','header':'ValueError: Flask supports only Content-Type and Content-Length response headers'}
  for flags in ([],['-O']):
   comp=run([rustc,'--edition=2021','-Awarnings',*flags,direct,'-o',binary],d);assert comp.returncode==0,comp.stderr
   got=run([binary],d,env);assert got.returncode==0 and not got.stderr and got.stdout==expected,(got.stderr,got.stdout[:100])
   for k,v in guards.items():
    g=run([binary,k],d,env);assert g.returncode==1 and not g.stdout and g.stderr==v.encode()+b'\n',g
  print(f'{len(bodies)} native response fixtures per mode, {sum(len(b.encode()) for b in bodies)} body bytes, {len(expected)} stdout bytes, SHA256 {sha(expected)}, {len(guards)} exact guards/mode, {members} pinned members',flush=True)
  # The source fixtures actually execute only our prewritten synthetic Python, with networking poisoned.
  p=d/'case.py';rs=d/'case.rs';out=bytearray();count=0
  launcher='import sys,runpy,socket;sys.path.insert(0,sys.argv[1]);import flask;from importlib.metadata import version;assert version("flask")=="3.1.3" and flask.__file__.startswith(sys.argv[1]+"/");\ndef forbidden(*a,**k):raise AssertionError("network forbidden")\nsocket.socket=socket.create_connection=socket.getaddrinfo=forbidden;runpy.run_path(sys.argv[2],run_name="__main__")'
  for src in workflows():
   p.write_text(src);got=run([sys.executable,'-I','-S','-c',launcher,ref,p],d);assert got.returncode==0 and not got.stderr,got.stderr
   out+=got.stdout;count+=1
   conv=run([sys.executable,'-I',converter,p,'-o',rs],d);assert conv.returncode==0,(src[:300],conv.stderr)
   generated=rs.read_bytes();assert b'mod py_flask' in generated and b'.register_get(' in generated and b'.test_client(' in generated and b'.get(' in generated
   for flags in ([],['-O']):
    comp=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',binary],d);assert comp.returncode==0,comp.stderr
    actual=run([binary],d,env);assert actual.returncode==0 and not actual.stderr and actual.stdout==got.stdout,(actual.stderr,actual.stdout[:200],got.stdout[:200])
  print(f'{count} source workflows/{count*2} actual Rust binaries; {len(out)} stdout bytes SHA256 {sha(out)}',flush=True)
  for src in BAD:
   p.write_text(src)
   for mode in ('stdout','fresh','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    cmd=[sys.executable,'-I',converter,p]+([] if mode=='stdout' else ['-o',rs]);q=run(cmd,d)
    assert q.returncode!=0 and not q.stdout and not (d/'MUST_NOT_EXIST').exists(),(src[:200],mode,q)
    if mode=='old':assert rs.read_bytes()==b'// keep\n'
    else:assert not rs.exists()
  print(f'{len(BAD)*3} atomic rejects',flush=True)
  p.write_text('print(1)\n');a=run([sys.executable,'-I',converter,p],d)
  for imp in ('import flask','from flask import Flask','import flask as f','from flask import Flask as F'):
   p.write_text(imp+'\nprint(1)\n');b=run([sys.executable,'-I',converter,p],d);assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_flask' not in b.stdout
  print('4 inert imports',flush=True)
if __name__=='__main__':main()
