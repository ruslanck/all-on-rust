"""Actual pinned feedparser title/count parity for canonical synthetic RSS bytes."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={'feedparser-6.0.14-py3-none-any.whl':'e35e3f760151b0c3b22cac9684155cae186a233e16c49bcbc6c49e91e3131137','feedparser_sgmllib-2.2.0-py3-none-any.whl':'291234ce8ef9c212f25736a006b38c2cda22efa06ac1b1965290c96cde32b19e'}
ROOT=Path(__file__).resolve().parents[1]
HEADER='from feedparser import parse\nfrom feedparser import parse as P\nimport feedparser\nimport feedparser as F\n'
def ordinary(c):return c in '\t\n\r' or 32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff
def esc(s):return ''.join({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}.get(c,c) for c in s)
def norm(s):return s.replace('\r\n','\n').replace('\r','\n').strip()
def raw_doc(title,items=()):
 return ('<rss version="2.0"><channel><title>'+title+'</title>'+''.join('<item><title>'+v+'</title></item>' for v in items)+'</channel></rss>').encode('utf-8')
def doc(title,items=()):return raw_doc(esc(title),map(esc,items))
def cases():
 vals=['',' ','  a  b  ','\t','\t a\t ','a b,c;d:e','\r','\n','\r\n','  a\r\n b\t c ', 'Привет & < > 😀','文言文','Café\xa0Ö','\u2028\u2029','\U0010ffff','\ue000','\ufffd','\U00010000','\ud7ff','&'*256,'😀'*256,' '*256,'\r\n'*128,'"'*256,"'"*256,'\ufeff','\u200b','https://example.invalid','<text:p>','<!DOCTYPE x>','&lt;','&amp;','&#65;','a<b>xy</b>','a]]>b']
 vals+=list(map(chr,range(32,127)))
 vals+=['a'*n for n in range(257)]
 r=random.Random(2172026)
 for i in range(100):
  vals.append(''.join(chr(k) for k in (r.choice([0x9,0xa,0xd,0x20,0x26,0x3c,0x3e,0x22,0x27,0x401,0x4e2d,0x1f600,0x2028,r.randrange(0x20,0x110000)]) for _ in range(r.randrange(0,257))) if ordinary(chr(k))))
 for i,v in enumerate(vals):
  items=tuple(vals[(i+j+1)%len(vals)] for j in range(i%17))
  b=doc(v,items)
  if len(b)<=16384:yield b,norm(v),len(items),norm(items[0]) if items else None
 for n in range(17):yield doc('',('x',)*n),'',n,'x' if n else None
 yield raw_doc('&amp;lt;&amp;amp;&amp;#65;',('&lt;b&gt;&quot;x&quot;&lt;/b&gt;',)),'&lt;&amp;&#65;',1,'<b>"x"</b>'
 yield raw_doc('a &gt; b',('a &apos; b',)),'a > b',1,"a ' b"
 for c in ('\u00a0','\u1680','\u2000','\u200a','\u2028','\u2029','\u202f','\u205f','\u3000'):
  yield doc(c+' x '+c,(c,)),'x',1,''
def expr(doc,i=0,mode='feed'):
 c=['parse','P','feedparser.parse','F.parse'][i%4]
 base=f'{c}({doc!r})'
 return {'feed':base+'.feed.title','count':'len('+base+'.entries)','first':base+'.entries[0].title'}[mode]
def rejects():
 w=doc('hello',('world',));s=expr(w)
 bad=[b'',w+b'\n',b' '+w,b'\xef\xbb\xbf'+w,w.replace(b'rss version="2.0"',b'rss version="1.0"'),w.replace(b'rss version="2.0"',b"rss version='2.0'"),w.replace(b'<channel>',b'<channel name="x">'),w.replace(b'<title>',b'<title type="html">'),w.replace(b'<title>hello</title>',b'<title/>'),w.replace(b'hello',b'<b>hello</b>'),w.replace(b'hello',b'a&b'),w.replace(b'hello',b'&unknown;'),w.replace(b'hello',b'&#65;'),w.replace(b'hello',b'&#x41;'),w.replace(b'hello',b'&amp'),w.replace(b'hello',b'&AMP;'),w.replace(b'hello',b'a>b'),w.replace(b'hello',b'a]]>b'),w.replace(b'hello',b'\x00'),w.replace(b'hello',b'\x7f'),w.replace(b'hello',b'\xc2\x85'),w.replace(b'hello',b'\xed\xa0\x80'),w.replace(b'hello',b'\xff'),w.replace(b'hello',b'\xef\xbf\xbe'),w.replace(b'hello',b'\xef\xbf\xbf'),w.replace(b'hello',b'&amp;'*257),doc('😀'*257),doc('\r\n'*129),doc('a',('x',)*17),doc('&'*256,('&'*256,)*16),w.replace(b'<item>',b'<item>\n'),w.replace(b'</item>',b'<link>https://example.invalid</link></item>'),w.replace(b'<item>',b'<item><description>test</description>'),w.replace(b'</channel>',b'<link>file:///MUST_NOT_EXIST</link></channel>'),b'<?xml version="1.0"?>'+w,b'<!DOCTYPE rss SYSTEM "file:///MUST_NOT_EXIST">'+w,w.replace(b'hello',b'<![CDATA[hello]]>'),w.replace(b'hello',b'<?test x?>'),w.replace(b'hello',b'<!--hello-->'),w.replace(b'<channel>',b'<channel xmlns="urn:x">'),w.replace(b'<title>hello</title>',b'<xi:include href="file:///MUST_NOT_EXIST"/>'),w.replace(b'</rss>',b''),b'https://example.invalid',b'file:///MUST_NOT_EXIST']
 for x in bad:yield 'print('+expr(x)+')\n'
 for a,b in [('parse('+repr(w)+')','parse("https://example.invalid")'),('parse('+repr(w)+')','parse("MUST_NOT_EXIST")'),('parse('+repr(w)+')','parse(data)'),('parse('+repr(w)+')','parse(1)'),('parse('+repr(w)+')','parse('+repr(w)+', resolve_relative_uris=False)'),('parse('+repr(w)+')','parse(url_file_stream_or_string='+repr(w)+')'),('.feed.title','.feed.description'),('.feed.title','.feed'),('.feed.title','.entries'),('.feed.title','.bozo')]:
  assert a in s;yield 'print('+s.replace(a,b,1)+')\n'
 e=expr(w,mode='first')
 for a,b in [('[0]','[-1]'),('[0]','[+0]'),('[0]','[True]'),('[0]','[1]'),('[0]','[idx]'),('.title','.link')]:
  yield 'print('+e.replace(a,b,1)+')\n'
 yield from ('print('+expr(doc('hello'),mode='first')+')\n','print(parse('+repr(w)+'))\n','print(parse)\n','len=1\nprint('+expr(w,mode='count')+')\n','parse=1\nprint('+s+')\n','__builtins__=1\nprint('+expr(w,mode='count')+')\n','from feedparser import parse as len\nprint('+expr(w,mode='count')+')\n','from feedparser import *\nprint('+s+')\n','from feedparser import FeedParserDict\nprint('+s+')\n','x: int=1\n__annotations__=1\nprint('+s+')\n')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 refs=[args.reference.resolve()/n for n in PINS]
 for p in refs:assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
 refenv=env|{'PYTHONPATH':os.pathsep.join(map(str,refs))}
 docs=list(cases());runs=total=atomics=0;sha=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-feedparser-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  require(run([sys.executable,'-S','-c',"import feedparser,feedparser_sgmllib,sys,importlib.metadata as m; assert [m.version(x) for x in ('feedparser','feedparser-sgmllib')]==['6.0.14','2.2.0']; assert all(sys.argv[1] in x.__file__ for x in (feedparser,feedparser_sgmllib))",args.reference.resolve()],refenv))
  for start in range(0,len(docs),24):
   batch=docs[start:start+24];source=HEADER;expected=[]
   for i,(w,h,n,f) in enumerate(batch):
    for mode,value in [('feed',h),('count',n)]+([('first',f)] if n else []):
     source+=f'print({expr(w,start+i,mode)})\n';expected.append(str(value))
   src.write_text(source,encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   assert want.stdout==''.join(v+'\n' for v in expected).encode('utf-8'),(start,want.stdout)
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_feedparser' in rust.read_bytes();src.unlink()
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
   src.write_text(decl+'\nprint(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_feedparser' not in got.stdout
 print(f'PASS feedparser: {len(docs)} synthetic RSS docs, {runs} actual binaries, {total} stdout bytes SHA {sha.hexdigest()}, {atomics} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
