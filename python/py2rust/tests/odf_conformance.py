"""Actual pinned odfpy semantic ODT generation, strict stored ZIP and XML."""
import argparse,base64,hashlib,io,json,os,random,shutil,struct,subprocess,sys,tarfile,tempfile,zipfile,zlib,xml.etree.ElementTree as ET
from pathlib import Path
PINS={'odfpy-1.4.1.tar.gz':'db766a6e59c5103212f3cc92ec8dd50a0f3a02790233ed0b52148b70d3c438ec','defusedxml-0.7.1-py2.py3-none-any.whl':'a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61'}
ROOT=Path(__file__).resolve().parents[1]
HEADER='from odf.opendocument import OpenDocumentText as O\nfrom odf.text import P\nfrom odf.opendocument import OpenDocumentText\nfrom odf.text import P as T\nimport io\nfrom io import BytesIO as B\nimport base64\nfrom base64 import b64encode as E\n'
MIME='application/vnd.oasis.opendocument.text'
PARTS=('mimetype','content.xml','styles.xml','meta.xml','META-INF/manifest.xml')
O='{urn:oasis:names:tc:opendocument:xmlns:office:1.0}';T='{urn:oasis:names:tc:opendocument:xmlns:text:1.0}';M='{urn:oasis:names:tc:opendocument:xmlns:manifest:1.0}'
def admitted(c):return (ord(c)&0xffff)<0xfffe and (c in '\t\n\r' or 32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff)
def normal(s):return s.replace('\r\n','\n').replace('\r','\n')
def cases():
 yield from ('',' ','  a  b  ','\r','\n','\t','\r\n','\r\r\n',' \t\r\n  a ','Привет & < > 😀','文言文','Café\xa0Ö','\u2028\u2029','\U0010fffd','\ue000','\ufffd','\U00010000','\ud7ff','&'*256,'😀'*256,' '*256,'\r\n'*128,'_x005f_','https://example.invalid','<text:p>','<!DOCTYPE x>')
 yield from map(chr,range(32,127))
 yield from (chr((plane<<16)+end) for plane in range(1,17) for end in (0xfffc,0xfffd))
 r=random.Random(2092026)
 for i in range(100):
  yield ''.join(chr(k) for k in (r.choice([0x9,0xa,0xd,0x20,0x26,0x3c,0x3e,0x401,0x4e2d,0x1f600,0x2028,r.randrange(0x20,0x110000)]) for _ in range(r.randrange(0,257))) if admitted(chr(k)))
 for i in range(257):yield 'a'*i
def group(text,i=0):
 d,b=('d','b') if i%2==0 else ('doc','buf')
 ctor,para,buf,enc=[('O','P','io.BytesIO','base64.b64encode'),('OpenDocumentText','T','B','E')][i%2]
 return f'{d}={ctor}()\n{d}.text.addElement({para}(text={text!r}))\n{b}={buf}()\n{d}.save({b})\nprint({enc}({b}.getvalue()).decode("ascii"))\n'
def rejects():
 s=group('hello')
 for a,b in [('O()','O("MUST_NOT_EXIST")'),('O()','O() or O()'),('d.text','other.text'),('addElement','append'),('P(text=','P(style="x",text='),('P(text=','P('),("'hello'","b'hello'"),("'hello'","1"),("'hello'","True"),("'hello'","None"),("'hello'","'a'*2"),("'hello'","f'hello'"),("'hello'","'\\x00'"),("'hello'","'\\x01'"),("'hello'","'\\x0b'"),("'hello'","'\\x0c'"),("'hello'","'\\x7f'"),("'hello'","'\\x85'"),("'hello'","'\\ud800'"),("'hello'","'\\ufffe'"),("'hello'","'\\uffff'"),("'hello'",repr('😀'*257)),('io.BytesIO()','io.BytesIO(b"x")'),('io.BytesIO()','open("MUST_NOT_EXIST","wb")'),('d.save(b)','d.save("MUST_NOT_EXIST")'),('d.save(b)','d.save(other)'),('d.save(b)','d.save(b, addsuffix=True)'),('b.getvalue()','other.getvalue()'),('b.getvalue()','b.read()'),('decode("ascii")','decode("utf-8")'),('decode("ascii")','decode()'),('b=io.BytesIO()','d=io.BytesIO()')]:
  assert a in s;yield s.replace(a,b,1)
 for plane in range(1,17):
  for end in (0xfffe,0xffff):yield s.replace("'hello'",repr(chr((plane<<16)+end)))
 yield from (s+'print(1)\n','print(1)\n'+s,s.replace('d.save(b)\n',''),s.replace("d.text.addElement(P(text='hello'))\n",""),s*17,'import os\n'+s,'from odf.text import *\n'+s,'import odf\n'+s,'from odf.opendocument import P\n'+s,'from odf.text import OpenDocumentText\n'+s,'from odf.text import P as print\n'+s,'from odf.opendocument import OpenDocumentText as __builtins__\n'+s,'print=1\n'+s,'O=1\n'+s,'P=1\n'+s,'def f()->int:\n    return 1\n'+s)
def check_wire(wire,v):
 assert len(wire)<=8192
 with zipfile.ZipFile(io.BytesIO(wire)) as z:
  assert tuple(z.namelist())==PARTS and not z.testzip() and not z.comment
  data={n:z.read(n) for n in PARTS}
  for i in z.infolist():assert i.compress_type==zipfile.ZIP_STORED and i.flag_bits==0 and not i.extra and not i.comment and i.date_time==(1980,1,1,0,0,0)
 body=bytearray();cd=bytearray()
 for name,b in data.items():
  n=name.encode('ascii');size=len(b);crc=zlib.crc32(b);off=len(body)
  body+=struct.pack('<I5H3I2H',0x04034b50,20,0,0,0,33,crc,size,size,len(n),0)+n+b
  cd+=struct.pack('<I6H3I5H2I',0x02014b50,20,20,0,0,0,33,crc,size,size,len(n),0,0,0,0,0,off)+n
 assert wire==body+cd+struct.pack('<I4H2IH',0x06054b50,0,0,5,5,len(cd),len(body),0)
 assert data['mimetype']==MIME.encode()
 roots={n:ET.fromstring(data[n]) for n in PARTS[1:]}
 for n in PARTS[1:]:assert b'<!' not in data[n] and b'<?' not in data[n]
 root=roots['content.xml'];assert root.tag==O+'document-content' and root.attrib=={O+'version':'1.2'}
 assert len(root)==1 and root[0].tag==O+'body' and len(root[0])==1 and root[0][0].tag==O+'text' and len(root[0][0])==1
 p=root[0][0][0];assert p.tag==T+'p' and not p.attrib and len(p)==0 and (p.text or '')==normal(v)
 for n,t in [('styles.xml','styles'),('meta.xml','meta')]:
  root=roots[n];assert root.tag==O+'document-'+t and root.attrib=={O+'version':'1.2'} and len(root)==1 and root[0].tag==O+t and not root[0].attrib and not len(root[0])
 root=roots['META-INF/manifest.xml'];assert root.tag==M+'manifest' and root.attrib=={M+'version':'1.2'}
 assert [(x.tag,dict(x.attrib),len(x)) for x in root]==[(M+'file-entry',{M+'full-path':'/',M+'media-type':MIME,M+'version':'1.2'},0)]+[(M+'file-entry',{M+'full-path':n,M+'media-type':'text/xml'},0) for n in PARTS[1:4]]
DECODER='''
import sys,json,base64,io
from odf.opendocument import load
from odf.text import P
from odf.teletype import extractText
for line in sys.stdin.buffer:
 d=load(io.BytesIO(base64.b64decode(line)))
 ps=d.getElementsByType(P)
 print(json.dumps([d.mimetype,len(ps),[extractText(p) for p in ps]],ensure_ascii=True,separators=(',',':')))
'''
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 refs=[args.reference.resolve()/n for n in PINS]
 for p in refs:assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-odf-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native';deps=folder/'reference'
  with tarfile.open(refs[0]) as t:t.extractall(deps,filter='data')
  refenv=env|{'PYTHONPATH':os.pathsep.join([str(deps/'odfpy-1.4.1'),str(refs[1])])}
  def run(argv,e=env,input=None):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,input=input,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  require(run([sys.executable,'-S','-c',"import odf,defusedxml,sys; assert sys.argv[1] in odf.__file__ and sys.argv[2] in defusedxml.__file__; assert defusedxml.__version__=='0.7.1'",deps,refs[1]],refenv))
  dec=folder/'decode.py';dec.write_text(DECODER)
  for start in range(0,len(docs),16):
   batch=docs[start:start+16];src.write_text(HEADER+''.join(group(v,i+start) for i,v in enumerate(batch)),encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   decoded=run([sys.executable,'-S',dec],refenv,want.stdout);require(decoded)
   assert [json.loads(line) for line in decoded.stdout.splitlines()]==[[MIME,1,[normal(v)]] for v in batch]
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_odf' in rust.read_bytes();src.unlink()
   prev=None
   for flags in ([],['-O']):
    require(run([rustc,'--edition=2021',*flags,rust,'-o',exe]));got=run([exe],env|{'PATH':''});require(got);assert not got.stderr
    if prev is not None:assert got.stdout==prev
    prev=got.stdout
    lines=got.stdout.splitlines();assert len(lines)==len(batch) and got.stdout.endswith(b'\n')
    for line,v in zip(lines,batch):
     wire=base64.b64decode(line,validate=True);assert base64.b64encode(wire)==line;check_wire(wire,v);sha.update(wire);total+=len(wire)
    observed=run([sys.executable,'-S',dec],refenv,got.stdout);require(observed);assert observed.stdout==decoded.stdout;runs+=1
  for stmt in rejects():
   src.write_text(HEADER+stmt)
   for mode in ('stdout','absent','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'UNCHANGED')
    got=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])]);assert got.returncode and not got.stdout and b'Traceback' not in got.stderr and b'input.py:' in got.stderr,(stmt[:200],mode,got.stdout[-800:],got.stderr)
    if mode=='existing':assert rust.read_bytes()==b'UNCHANGED'
    else:assert not rust.exists()
    assert not (folder/'MUST_NOT_EXIST').exists();atomics+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
  for decl in HEADER.splitlines()[:4]:
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_odf' not in got.stdout
 print(f'PASS odf: {len(docs)} synthetic ODT, {runs} actual binaries, {total} validated canonical ODT bytes, SHA {sha.hexdigest()}, {atomics} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
