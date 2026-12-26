"""Pinned python-pptx one-slide/one-textbox semantic PPTX generation parity."""
import argparse,base64,hashlib,io,json,os,random,re,shutil,struct,subprocess,sys,tempfile,zlib,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
PINS={
 'python_pptx-1.0.2-py3-none-any.whl':'160838e0b8565a8b1f67947675886e9fea18aa5e795db7ae531606d68e785cba',
 'lxml-6.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl':'54a7f95e4de5fb94e2f9f4b9055c6ba33bf3d628fd77a1d647c5923caa2cdcdc',
 'pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl':'42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca',
 'typing_extensions-4.16.0-py3-none-any.whl':'481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8',
 'xlsxwriter-3.3.5-py3-none-any.whl':'655bd84020f3edbff5b5b6bd188d0b9865064c999aafccdae63e44d3f9dadf7e'}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import io\nfrom io import BytesIO as B\nimport base64\nfrom base64 import b64encode as E\nfrom pptx import Presentation as P\nimport pptx as X\nimport pptx\n"
W=9144000;H=6858000
P='http://schemas.openxmlformats.org/presentationml/2006/main';A='http://schemas.openxmlformats.org/drawingml/2006/main';R='http://schemas.openxmlformats.org/package/2006/relationships';T='http://schemas.openxmlformats.org/package/2006/content-types';OR='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
N={'p':P,'a':A,'r':R,'t':T}
RELATIONS={
 '_rels/.rels':[('rId1','officeDocument','ppt/presentation.xml')],
 'ppt/_rels/presentation.xml.rels':[('rId1','slideMaster','slideMasters/slideMaster1.xml'),('rId2','slide','slides/slide1.xml')],
 'ppt/slides/_rels/slide1.xml.rels':[('rId1','slideLayout','../slideLayouts/slideLayout1.xml')],
 'ppt/slideMasters/_rels/slideMaster1.xml.rels':[('rId1','slideLayout','../slideLayouts/slideLayout1.xml'),('rId2','theme','../theme/theme1.xml')],
 'ppt/slideLayouts/_rels/slideLayout1.xml.rels':[('rId1','slideMaster','../slideMasters/slideMaster1.xml')],}
PARTS=('[Content_Types].xml','_rels/.rels','ppt/presentation.xml','ppt/_rels/presentation.xml.rels','ppt/slides/slide1.xml','ppt/slides/_rels/slide1.xml.rels','ppt/slideMasters/slideMaster1.xml','ppt/slideMasters/_rels/slideMaster1.xml.rels','ppt/slideLayouts/slideLayout1.xml','ppt/slideLayouts/_rels/slideLayout1.xml.rels','ppt/theme/theme1.xml')
def admitted(c):
 return 0x20<=ord(c)<=0x7e or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff
def cases():
 values=['',' ','  x  ','Привет & < > 😀','文言文','Café\xa0Ö','\u2028\u2029','\U0010ffff','\ue000','\ufffd','\U00010000','\ud7ff','x005F_','_x0041','"\'&<>','&'*256,'😀'*256,' '*256]
 values+=list(''.join(chr(i) for i in range(32,127)))
 rng=random.Random(2082026)
 for i in range(100):
  n=rng.randrange(0,257);v=''.join(chr(k) for k in (rng.choice([0x20,0x26,0x3c,0x3e,0x401,0x4e2d,0x1f600,0x2028,rng.randrange(0x20,0x110000)]) for _ in range(n)) if admitted(chr(k)))
  if not re.search(r'_[xX][0-9A-Fa-f]{4}_',v):values.append(v)
 for i,v in enumerate(values):
  if i%7==0:x,y,w,h=0,0,W,H
  elif i%7==1:x,y,w,h=W-1,H-1,1,1
  elif i%7==2:x,y,w,h=0,H-1,W,1
  elif i%7==3:x,y,w,h=W-1,0,1,H
  else:x=rng.randrange(W);y=rng.randrange(H);w=rng.randrange(1,W-x+1);h=rng.randrange(1,H-y+1)
  yield (x,y,w,h,v)
def group(v,i=0):
 x,y,w,h,text=v;p,s,t,b=('p','s','t','b') if i%2==0 else ('prs2','slide2','box2','buf2')
 ctor,buf,enc=[('P','io.BytesIO','base64.b64encode'),('X.Presentation','B','E'),('pptx.Presentation','B','E')][i%3]
 return (f'{p}={ctor}()\n{s}={p}.slides.add_slide({p}.slide_layouts[6])\n{t}={s}.shapes.add_textbox({x},{y},{w},{h})\n{t}.text={text!r}\nprint(len({p}.slides),len({s}.shapes),{t}.left,{t}.top,{t}.width,{t}.height,{t}.text)\n{b}={buf}()\n{p}.save({b})\nprint({enc}({b}.getvalue()).decode("ascii"))\n')
def rejects():
 s=group((1,2,3,4,'hello'));out=[]
 for a,b in [('P()','P("MUST_NOT_EXIST")'),('P()','P(pptx="MUST_NOT_EXIST")'),('P()','P(1)'),('p.slide_layouts[6]','p.slide_layouts[0]'),('p.slide_layouts[6]','p.slide_layouts[+6]'),('p.slide_layouts[6]','p.slide_layouts[True]'),('p.slide_layouts[6]','other.slide_layouts[6]'),('p.slides.add_slide','p.slides.add'),('s.shapes.add_textbox','s.shapes.add_shape'),('s.shapes.add_textbox','other.shapes.add_textbox'),('add_textbox(1,2,3,4)','add_textbox(-1,2,3,4)'),('add_textbox(1,2,3,4)','add_textbox(1,-2,3,4)'),('add_textbox(1,2,3,4)','add_textbox(+1,2,3,4)'),('add_textbox(1,2,3,4)','add_textbox(True,2,3,4)'),('add_textbox(1,2,3,4)','add_textbox(1,2,0,4)'),('add_textbox(1,2,3,4)','add_textbox(1,2,3,0)'),('add_textbox(1,2,3,4)','add_textbox(9144000,0,1,1)'),('add_textbox(1,2,3,4)','add_textbox(0,6858000,1,1)'),('add_textbox(1,2,3,4)','add_textbox(0,0,9144001,1)'),('add_textbox(1,2,3,4)','add_textbox(0,0,1,6858001)'),('add_textbox(1,2,3,4)','add_textbox(1.0,2,3,4)'),('add_textbox(1,2,3,4)','add_textbox(1+1,2,3,4)'),('add_textbox(1,2,3,4)','add_textbox(left=1,top=2,width=3,height=4)'),('add_textbox(1,2,3,4)','add_textbox(1,2,3,4,0)'),('t.text=','t.name='),('t.text=','other.text='),("'hello'","b'hello'"),("'hello'","1"),("'hello'","True"),("'hello'","None"),("'hello'","'a'*2"),("'hello'","'\\x00'"),("'hello'","'\\r'"),("'hello'","'\\t'"),("'hello'","'\\n'"),("'hello'","'\\x7f'"),("'hello'","'\\x85'"),("'hello'","'\\ud800'"),("'hello'","'\\ufffe'"),("'hello'","'\\uffff'"),("'hello'",repr('😀'*257)),("'hello'","'_x005F_'"),("'hello'","'_X0041_'"),('len(p.slides)','len(s.slides)'),('len(s.shapes)','len(t.shapes)'),('t.left,t.top','t.top,t.left'),('t.width','t.height'),('t.text)','s.text)'),('io.BytesIO()','io.BytesIO(b"x")'),('io.BytesIO()','open("MUST_NOT_EXIST","wb")'),('p.save(b)','p.save("MUST_NOT_EXIST")'),('p.save(b)','p.save(other)'),('p.save(b)','p.save(file=b)'),('b.getvalue()','other.getvalue()'),('b.getvalue()','b.read()'),('decode("ascii")','decode("utf-8")'),('decode("ascii")','decode()'),('s=p.slides','p=p.slides'),('t=s.shapes','s=s.shapes'),('b=io.BytesIO()','t=io.BytesIO()')]:
  assert a in s,a;out.append(s.replace(a,b,1))
 out.extend([s+'print(1)\n','print(1)\n'+s,s.replace("p.save(b)\n",""),s.replace("t.text='hello'\n",""),s.replace('t.text=','t.text=t.text+'),s+'p=P()\n',s*17,'import os\n'+s,'from pptx import *\n'+s,'from pptx import Presentation as print\n'+s,'from pptx import Presentation as __builtins__\n'+s,'print=1\n'+s,'len=1\n'+s,'P=1\n'+s,'def f()->int:\n    return 1\n'+s])
 return out

def check_wire(wire,v):
 x,y,w,h,text=v;assert len(wire)<=32768
 with zipfile.ZipFile(io.BytesIO(wire)) as z:
  assert tuple(z.namelist())==PARTS and not z.testzip() and z.comment==b''
  data={n:z.read(n) for n in PARTS}
  for info in z.infolist():assert info.compress_type==zipfile.ZIP_STORED and info.flag_bits==0 and not info.extra and not info.comment and info.date_time==(1980,1,1,0,0,0)
 # Independently reconstruct deterministic local/central/EOCD records from
 # checked XML bytes, including CRC/offset/size. No trust in zipfile alone.
 body=bytearray();cd=bytearray()
 for name,b in data.items():
  n=name.encode('ascii');size=len(b);crc=zlib.crc32(b);off=len(body)
  body+=struct.pack('<I5H3I2H',0x04034b50,20,0,0,0,33,crc,size,size,len(n),0)+n+b
  cd+=struct.pack('<I6H3I5H2I',0x02014b50,20,20,0,0,0,33,crc,size,size,len(n),0,0,0,0,0,off)+n
 assert wire==body+cd+struct.pack('<I4H2IH',0x06054b50,0,0,11,11,len(cd),len(body),0)
 roots={}
 for name,b in data.items():
  assert b'<!' not in b and b'<?' not in b, name
  roots[name]=ET.fromstring(b)
 for name,rels in RELATIONS.items():
  root=roots[name];assert root.tag=='{'+R+'}Relationships'
  assert [dict(child.attrib) for child in list(root)]==[{'Id':i,'Type':OR+t,'Target':dest} for i,t,dest in rels]
  assert all(child.tag=='{'+R+'}Relationship' and not len(child) for child in root)
 pr=roots['ppt/presentation.xml'];assert len(pr.findall('p:sldIdLst/p:sldId',N))==1 and len(pr.findall('p:sldMasterIdLst/p:sldMasterId',N))==1
 assert pr.find('p:sldSz',N).attrib=={'cx':str(W),'cy':str(H),'type':'screen4x3'}
 sl=roots['ppt/slides/slide1.xml'];sh=sl.findall('p:cSld/p:spTree/p:sp',N);assert len(sh)==1
 t=sh[0];assert t.find('p:nvSpPr/p:cNvPr',N).attrib=={'id':'2','name':'TextBox 1'} and t.find('p:nvSpPr/p:cNvSpPr',N).attrib=={'txBox':'1'}
 assert t.find('p:spPr/a:xfrm/a:off',N).attrib=={'x':str(x),'y':str(y)} and t.find('p:spPr/a:xfrm/a:ext',N).attrib=={'cx':str(w),'cy':str(h)}
 ps=t.findall('p:txBody/a:p',N);assert len(ps)==1;ts=ps[0].findall('a:r/a:t',N);assert len(ts)==bool(text) and (ts[0].text if ts else '')==text
 lay=roots['ppt/slideLayouts/slideLayout1.xml'];assert lay.attrib['type']=='blank' and lay.find('p:cSld',N).attrib['name']=='Blank'
 assert roots['ppt/theme/theme1.xml'].find('a:themeElements/a:clrScheme',N) is not None
 forbidden={'hlinkClick','hlinkMouseOver','pic','graphicFrame','oleObj','videoFile','audioFile','blip','fld','ph'}
 assert all(e.tag.split('}')[-1] not in forbidden for root in roots.values() for e in root.iter())

DECODER='''import sys,io,base64,json,pptx,zipfile
for line in sys.stdin.buffer:
 wire=base64.b64decode(line.strip(),validate=True)
 with zipfile.ZipFile(io.BytesIO(wire)) as z:assert not z.testzip()
 p=pptx.Presentation(io.BytesIO(wire));s=p.slides[0];t=s.shapes[0]
 assert not t.is_placeholder and t.has_text_frame and not t.click_action.hyperlink.address
 ps=t.text_frame.paragraphs;assert len(ps)==1 and len(ps[0].runs)==bool(t.text)
 assert all(not run.hyperlink.address for run in ps[0].runs)
 print(json.dumps([p.slide_width,p.slide_height,len(p.slides),len(s.shapes),s.slide_layout.name,int(t.shape_type),t.shape_id,t.name,t.left,t.top,t.width,t.height,t.text,len(ps),len(ps[0].runs)],ensure_ascii=True,separators=(',',':')))
'''
def expected(v):
 x,y,w,h,text=v;return [W,H,1,1,'Blank',17,2,'TextBox 1',x,y,w,h,text,1,int(bool(text))]
def projection(v):return ('1 1 %d %d %d %d %s'%v).encode('utf-8')
def unpack(stdout,batch):
 lines=stdout.split(b'\n');assert lines[-1]==b'' and len(lines)==2*len(batch)+1
 assert lines[::2][:-1]==[projection(v) for v in batch];return lines[1::2]
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 wheels=[args.reference.resolve()/n for n in PINS]
 for p in wheels:assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-pptx-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native';deps=folder/'reference'
  for wheel in wheels:
   with zipfile.ZipFile(wheel) as z:
    for n in z.namelist():assert not Path(n).is_absolute() and '..' not in Path(n).parts,n
    z.extractall(deps)
  refenv=env|{'PYTHONPATH':str(deps)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import pptx,lxml,PIL,xlsxwriter,typing_extensions,sys,importlib.metadata as m; assert m.version('python-pptx')=='1.0.2' and m.version('lxml')=='6.1.1' and m.version('Pillow')=='13.0.0' and m.version('XlsxWriter')=='3.3.5' and m.version('typing-extensions')=='4.16.0'; assert all(sys.argv[1] in x.__file__ for x in (pptx,lxml,PIL,xlsxwriter,typing_extensions))",deps],refenv);require(probe)
  dec=folder/'decode.py';dec.write_text(DECODER)
  for start in range(0,len(docs),16):
   batch=docs[start:start+16];src.write_text(HEADER+''.join(group(v,i+start) for i,v in enumerate(batch)),encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   ref_lines=unpack(want.stdout,batch)
   decoded=subprocess.run([sys.executable,'-S',str(dec)],cwd=folder,env=refenv,input=b'\n'.join(ref_lines)+b'\n',capture_output=True,timeout=120);require(decoded)
   assert [json.loads(line) for line in decoded.stdout.splitlines()]==[expected(v) for v in batch]
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_pptx' in rust.read_bytes();src.unlink()
   prev=None
   for flags in ([],['-O']):
    require(run([rustc,'--edition=2021',*flags,rust,'-o',exe]));got=run([exe],env|{'PATH':''});require(got);assert not got.stderr
    if prev is not None:assert got.stdout==prev
    prev=got.stdout
    lines=unpack(got.stdout,batch)
    for line,v in zip(lines,batch):
     wire=base64.b64decode(line,validate=True);assert base64.b64encode(wire)==line;check_wire(wire,v);sha.update(wire);total+=len(wire)
    observed=subprocess.run([sys.executable,'-S',str(dec)],cwd=folder,env=refenv,input=b'\n'.join(lines)+b'\n',capture_output=True,timeout=120);require(observed);assert observed.stdout==decoded.stdout;runs+=1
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
  for decl in HEADER.splitlines()[4:]+['from pptx import Presentation']:
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_pptx' not in got.stdout
 print(f'PASS pptx: {len(docs)} synthetic PPTX, {runs} actual binaries, {total} validated canonical PPTX bytes, SHA {sha.hexdigest()}, {atomics} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
