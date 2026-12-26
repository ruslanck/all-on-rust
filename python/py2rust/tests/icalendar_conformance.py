"""Actual pinned icalendar SUMMARY reference and native parser parity."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
 'icalendar-7.3.3-py3-none-any.whl':'8bc797aab033668a20228951b8106f01cdc5f4ceb44f48df9f3a303c5ad4a278',
 'python_dateutil-2.9.0.post0-py2.py3-none-any.whl':'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427',
 'six-1.17.0-py2.py3-none-any.whl':'4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274',
 'typing_extensions-4.16.0-py3-none-any.whl':'481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8',
 'tzdata-2026.6-py2.py3-none-any.whl':'0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec'}
ROOT=Path(__file__).resolve().parents[1]
HEADER='from icalendar import Calendar\nfrom icalendar import Calendar as C\nimport icalendar\nimport icalendar as I\n'
def ordinary(c):return c=='\t' or 32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff
def esc(s):return ''.join({'\\':'\\\\',';':'\\;',',':'\\,','\n':'\\n'}.get(c,c) for c in s)
def wire(raw='',eol='\n',prod='-//Py2Rust//EN',folds=()):
 return eol.join(['BEGIN:VCALENDAR','VERSION:2.0','PRODID:'+prod,'BEGIN:VEVENT','SUMMARY:'+raw,*folds,'END:VEVENT','END:VCALENDAR',''])
def cases():
 vals=['',' ','  a  b  ','\t','\t a\t ','a b,c;d:e','\\n\\N\\,\\;','\n','\n\n','a\nB','\\\n','Привет & < > 😀','文言文','Café\xa0Ö','\u2028\u2029','\U0010ffff','\ue000','\ufffd','\U00010000','\ud7ff','&'*256,'😀'*256,' '*256,'\n'*256,'\\'*256,','*256,';'*256,'\ufeff','\u200b','https://example.invalid','BEGIN:VEVENT','<!DOCTYPE x>']
 vals+=list(map(chr,range(32,127)))
 vals+=['a'*n for n in range(257)]
 r=random.Random(2132026)
 for i in range(100):
  vals.append(''.join(chr(k) for k in (r.choice([0x9,0xa,0x20,0x26,0x3c,0x3e,0x2c,0x3b,0x5c,0x401,0x4e2d,0x1f600,0x2028,r.randrange(0x20,0x110000)]) for _ in range(r.randrange(0,257))) if k==10 or ordinary(chr(k))))
 for i,v in enumerate(vals):
  raw=esc(v);eol='\r\n' if i%2 else '\n';prod='A' if i%5==0 else ('a'*128 if i%5==1 else '-//Test suite v1.2_3//EN')
  if len(raw)>1 and i%3==0:
   # Preserve every raw character, split across even escape pairs.
   cuts=sorted(r.sample(range(1,len(raw)),min(16,len(raw)-1,r.randrange(1,17))))
   pieces=[raw[a:b] for a,b in zip([0]+cuts,cuts+[len(raw)])]
   w=wire(pieces[0],eol,prod,tuple((' ' if k%2 else '\t')+x for k,x in enumerate(pieces[1:])))
  else:w=wire(raw,eol,prod)
  yield (w.encode() if i%4==0 else w,v)
 for nl in ('\n','\r\n'):
  yield wire(r'\N',nl),'\n'
  yield wire('',nl,folds=(' a','\t b',' \\', ' n')),'a b\n'
  yield wire('',nl,folds=('  ',)*16),' '*16
  yield wire(r'\\',nl,folds=(' n',)),r'\n'
def expr(doc,i=0):
 c=['Calendar','C','icalendar.Calendar','I.Calendar'][i%4]
 return f"str({c}.from_ical({doc!r}).walk('VEVENT')[0]['SUMMARY'])"
def rejects():
 w=wire('hello');s=expr(w)
 bad=[w[:-1],w+'\n',w.replace('VERSION:2.0','VERSION:1.0'),w.replace('VERSION:2.0','VERSION:2.0\nX-OTHER:1'),w.replace('PRODID:-//Py2Rust//EN','PRODID:'),w.replace('PRODID:-//Py2Rust//EN','PRODID: x'),w.replace('PRODID:-//Py2Rust//EN','PRODID:x '),w.replace('PRODID:-//Py2Rust//EN','PRODID:a:b'),w.replace('PRODID:-//Py2Rust//EN','PRODID:'+'a'*129),w.replace('BEGIN:VEVENT','BEGIN:VTODO'),w.replace('SUMMARY:hello','SUMMARY;LANGUAGE=en:hello'),w.replace('SUMMARY:hello','summary:hello'),w.replace('SUMMARY:hello','SUMMARY:hello\nDESCRIPTION:x'),w.replace('SUMMARY:hello','SUMMARY:hello\nSUMMARY:world'),w.replace('END:VEVENT','END:VEVENT\nBEGIN:VEVENT\nSUMMARY:extra\nEND:VEVENT'),w.replace('SUMMARY:hello','SUMMARY:hello\n '),w.replace('SUMMARY:hello','SUMMARY:hello\n\t'),wire('a',folds=(' b',)*17),w.replace('VERSION:2.0','VERSION:2.0\r'),w.replace('END:VEVENT\nEND:VCALENDAR','END:VEVENT\r\nEND:VCALENDAR'),wire('abc\\'),wire(r'abc\x'),wire('a,b'),wire('a;b'),wire('a\r'),wire('a\x00'),wire('a\x7f'),wire('a\x85'),wire('a\ud800'),wire('a\ufffe'),wire('a\uffff'),wire('😀'*257),wire('a'*2049),b'\xff',w.encode()+b'\xc0\x80',w.encode().replace(b'hello',b'\xed\xa0\x80')]
 for x in bad:yield 'print('+expr(x)+')\n'
 for a,b in [('from_ical(','from_ical(st='),('from_ical(','from_ical(open("MUST_NOT_EXIST").read() or '),('from_ical('+repr(w)+')','from_ical('+repr(w)+', multiple=True)'),('from_ical('+repr(w)+')','from_ical(1)'),('from_ical('+repr(w)+')','from_ical(b"abc")'),('from_ical('+repr(w)+')','from_ical(doc)'),(".walk('VEVENT')",".walk('VCALENDAR')"),(".walk('VEVENT')",".walk()"),(".walk('VEVENT')",".walk(name='VEVENT')"),(".walk('VEVENT')",".walk('VEVENT', 'SUMMARY')"),("[0]","[-1]"),("[0]","[+0]"),("[0]","[True]"),("[0]","[1]"),("['SUMMARY']","['summary']"),("['SUMMARY']","['DESCRIPTION']"),("['SUMMARY']","[key]"),('str(','repr('),('str(','str(object='),('str(','len(')]:
  assert a in s
  yield 'print('+s.replace(a,b,1)+')\n'
 yield from ('print(Calendar.from_ical('+repr(w)+'))\n','print(Calendar.from_ical('+repr(w)+").walk('VEVENT')[0]['SUMMARY'])\n",'print(Calendar())\n','print(Calendar)\n','str=1\nprint('+s+')\n','Calendar=1\nprint('+s+')\n','__builtins__=1\nprint('+s+')\n','def str(x: str)->str:\n    return x\nprint('+s+')\n','from icalendar import Calendar as str\nprint('+s+')\n','from icalendar import *\nprint('+s+')\n','from icalendar import Event\nprint('+s+')\n','x: int=1\n__annotations__=1\nprint('+s+')\n')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 refs=[args.reference.resolve()/n for n in PINS]
 for p in refs:assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 refenv=env|{'PYTHONPATH':os.pathsep.join(map(str,refs))}
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-icalendar-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  require(run([sys.executable,'-S','-c',"import icalendar,dateutil,six,tzdata,typing_extensions,sys,importlib.metadata as m; assert [m.version(x) for x in ('icalendar','python-dateutil','six','tzdata','typing-extensions')]==['7.3.3','2.9.0.post0','1.17.0','2026.6','4.16.0']; assert all(sys.argv[1] in x.__file__ for x in (icalendar,dateutil,six,tzdata,typing_extensions))",args.reference.resolve()],refenv))
  for start in range(0,len(docs),24):
   batch=docs[start:start+24];src.write_text(HEADER+''.join(f'print({expr(w,start+i)})\n' for i,(w,v) in enumerate(batch)),encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   assert want.stdout==''.join(v+'\n' for w,v in batch).encode('utf-8'),(start,want.stdout)
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_icalendar' in rust.read_bytes();src.unlink()
   for flags in ([],['-O']):
    require(run([rustc,'--edition=2021',*flags,rust,'-o',exe]));got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout
    sha.update(got.stdout);total+=len(got.stdout);runs+=1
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
  for decl in HEADER.splitlines():
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_icalendar' not in got.stdout
 print(f'PASS icalendar: {len(docs)} synthetic calendars, {runs} actual binaries, {total} stdout bytes SHA {sha.hexdigest()}, {atomics} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
