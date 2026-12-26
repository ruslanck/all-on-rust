"""Pinned Docutils 0.23.2 safe literal title projection parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path,PurePosixPath
PIN='6a1fd7a2f948c0f79c004e7667a1e33a7bd201c3eacdcdede797bf5d5ac23d57'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import docutils.core\nimport docutils.core as dc\nfrom docutils import core as C\nfrom docutils.core import publish_parts as P\n'
CFG={'file_insertion_enabled':False,'raw_enabled':False,'stylesheet_path':'','embed_stylesheet':False,'halt_level':2,'_disable_config':True}
def expr(source,key='title',ctor='P',positional=True,cfg=CFG):
 return f'{ctor}({"" if positional else "source="}{source!r},writer_name="html5",settings_overrides={cfg!r})[{key!r}]'
def docs():
 yield from ('A\n=', 'Я\n-', 'Ёж\r\n====','Привет мир\r-----------\r','A & B\n=====\n','A "B" C\n=======',
             "A 'B' C\n--------","A.B\n===",'A  Б\n=====', 'A&B\n===', '1. Title\n========',
             'x'*512+'\n'+'-'*512,'я'*512+'\r\n'+'='*512+'\r\n','A'+'&'*510+'B\n'+'='*512,
             'Title\n'+'='*512, 'A " & \' B\n============')
 rng=random.Random(1842026);letters='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя'
 chars=letters+' ,.!?\'"()+-=&'
 for i in range(650):
  n=rng.randrange(1,80);title=rng.choice(letters) if n==1 else rng.choice(letters)+''.join(rng.choice(chars) for _ in range(n-2))+rng.choice(letters)
  sep=rng.choice(['\n','\r','\r\n']);yield title+sep+rng.choice('=-')*rng.randrange(n,513)+(sep if rng.randrange(2) else '')
def atomic_statements():
 base='P("A\\n=",writer_name="html5",settings_overrides='+repr(CFG)+')'
 cfg=repr(CFG)
 yield from [base,base+'["body"]',base+'["fragment"]',base+'[0]',base+'[True]',base+'[:]',base+'.get("title")',
             'P("A\\n=")["title"]','P("A\\n=",writer_name="html5")["title"]',
             'P("A\\n=",settings_overrides='+cfg+')["title"]',
             'P("A\\n=",writer_name="html",settings_overrides='+cfg+')["title"]',
             'P("A\\n=","html5",settings_overrides='+cfg+')["title"]',
             'P("A\\n=",writer_name="html5",settings_overrides='+cfg+',source_path="MUST_NOT_EXIST")["title"]',
             'P("A\\n=",writer_name="html5",settings_overrides='+cfg+',destination_path="MUST_NOT_EXIST")["title"]',
             'P(b"A\\n=",writer_name="html5",settings_overrides='+cfg+')["title"]',
             'P(open("MUST_NOT_EXIST","w"),writer_name="html5",settings_overrides='+cfg+')["title"]',
             'P("A\\n="+"",writer_name="html5",settings_overrides='+cfg+')["title"]',
             'P("A\\ud800\\n=",writer_name="html5",settings_overrides='+cfg+')["title"]',
             'P(*["A\\n="],writer_name="html5",settings_overrides='+cfg+')["title"]',
             'P(source="A\\n=",writer_name="html5",settings_overrides='+cfg+',**{})["title"]',
             'P("A\\n=",source="A\\n=",writer_name="html5",settings_overrides='+cfg+')["title"]',
             'P("A\\n=",writer_name="html5",settings_overrides='+cfg[:-1]+',**{})["title"]',
             'P("A\\n=",writer_name="html5",settings_overrides='+cfg[:-1]+', "raw_enabled":False})["title"]',
             'from docutils.core import *','from docutils.core import publish_doctree','from docutils import publish_parts',
             'import docutils','import docutils.core as print','from docutils.core import publish_parts as __builtins__',
             'P=2','C=2','docutils=2','dc=2',
             'x="A\\n="\nP(x,writer_name="html5",settings_overrides='+cfg+')["title"]',
             'x=0\nP("A\\n=",writer_name="html5",settings_overrides=x)["title"]',
             'x="title"\n'+base+'[x]',expr('x'*4097)]
 for k,v in CFG.items():
  yield expr('A\n=',cfg={x:y for x,y in CFG.items() if x!=k})
  yield expr('A\n=',cfg=CFG|{k:1 if type(v) is bool else False})
 yield expr('A\n=',cfg=CFG|{'raw_enabled':True})
 yield expr('A\n=',cfg=CFG|{'file_insertion_enabled':True})
 yield expr('A\n=',cfg=CFG|{'stylesheet':'MUST_NOT_EXIST'})
def runtime_docs():
 yield from ('','A','A\n','\n=', 'A\n=\n\n','A\n=\nbody','A\n=\nB\n=','\nA\n=','A\n+=','A\n_','A\n= ','A\n==--',
             'AB\n=', 'A\n'+'='*513,'A'*513+'\n'+'='*513,' A\n==','A \n==','A!\n==','A * B\n=====','A `B` C\n=======',
             'A_B\n===','A | B\n=====','A [B] C\n=======','A < B\n=====','A > B\n=====','A \\ B\n=====','A / B\n=====',
             'A @ B\n=====','A: B\n====','www.example\n===========','A www.Example B\n===============','A\tB\n===',
             'A\x00B\n===','A\u00a0B\n===','A\u2028B\n===','AéB\n===','A中B\n====','A🦀B\n====','A\u0301B\n===',
             '.. include:: MUST_NOT_EXIST\n==========================','.. raw:: html\n============','.. image:: http://example.invalid\n================================',
             ':field: value\n=============','A\n=\n.. include:: MUST_NOT_EXIST','A\n=\n.. raw:: html')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON') and not k.startswith('DOCUTILS')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-docutils-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  ref=folder/'reference';ref.mkdir()
  with zipfile.ZipFile(wheel) as z:
   for member in z.namelist():
    if member.startswith('docutils/') and '..' not in PurePosixPath(member).parts:z.extract(member,ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import docutils,sys; assert docutils.__version__=='0.23.2'; assert sys.argv[1] in docutils.__file__",str(ref)],refenv);require(probe)
  values=list(docs())
  for start in range(0,len(values),24):
   snippets=[]
   for j,t in enumerate(values[start:start+24]):
    ctor=['docutils.core.publish_parts','dc.publish_parts','C.publish_parts','P'][j%4]
    for key in ('title','html_title'):
     snippets.append('print('+expr(t,key,ctor,j%2==0,CFG if j%3 else dict(reversed(list(CFG.items()))))+',end="")')
   src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_docutils' in rust.read_bytes()
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got)
    assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(values[start:start+24])
  for t in runtime_docs():
   statement='print('+expr(t)+',end="")'
   src.write_text(HEADER+statement+'\n');require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and b'Docutils subset title error' in r.stderr,(statement[:100],r.returncode,r.stderr)
    bad+=1
   assert not (folder/'MUST_NOT_EXIST').exists()
  for line in atomic_statements():
   src.write_text(HEADER+line+'\n')
   for mode in ('stdout','new','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'old')
    r=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])])
    assert r.returncode!=0 and not r.stdout and b'input.py:' in r.stderr,(line[:100],r.returncode,r.stderr)
    assert rust.read_bytes()==b'old' if mode=='existing' else not rust.exists()
    assert not (folder/'MUST_NOT_EXIST').exists();atomics+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
  for decl in ('import docutils.core\n','import docutils.core as dc\n','from docutils import core\n','from docutils import core as C\n','from docutils.core import publish_parts\n','from docutils.core import publish_parts as P\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_docutils' not in got.stdout
 print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural failures, {atomics} atomic rejects, 6 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
