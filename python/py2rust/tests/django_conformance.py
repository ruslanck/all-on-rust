#!/usr/bin/env python3
"""Pinned local ASCII Django slugify differential tests; no network or settings."""
import argparse,hashlib,pathlib as P,random,subprocess as sp,sys,tempfile,zipfile,json
PINS={
'django-5.2.20-py3-none-any.whl':'3b06f7a4843dea6bc14e33daf2044a40dc6df8c2105765ea03a29c64b61be0e0',
'asgiref-3.14.0-py3-none-any.whl':'45b323f140cf35211151344b25541a7221a54ac103353dff0eb9ef3a70817bf9',
'sqlparse-0.6.1-py3-none-any.whl':'3be5a72d04c873d690d7c6dedd33d6fae2ef82759881ceec02fc2efd0cba564f'}
HEAD='import django.utils.text\nimport django.utils.text as D\nfrom django.utils import text as T\nfrom django.utils.text import slugify as S\n'
NAMES=['django.utils.text.slugify','D.slugify','T.slugify','S']
SAMPLE=HEAD+'print(S("  Hello, World -- 2026!  ", allow_unicode=False))\nprint(D.slugify("__A_B__",False))\nprint(T.slugify("A!B -- C"))\nprint(django.utils.text.slugify("A\\x1cB\\x00C"))\n'
EXPECTED=b'hello-world-2026\na_b\nab-c\na-bc\n'
BAD=[HEAD+x+'\n' for x in [
'print(S())','print(S(value="a"))','print(S(1))','print(S(b"a"))','print(S(True))','print(S(None))','print(S("é"))','print(S("ё"))','print(S("🐍"))','print(S("\\ud800"))',
'print(S("a",True))','print(S("a",0))','print(S("a",False,False))','print(S("a",allow_unicode=True))','print(S("a",allow_unicode=0))','print(S("a",allow_unicode=None))','print(S("a",unknown=False))','print(S("a",False,allow_unicode=False))','print(S("a",**{}))','print(S(*["a"]))',
'a="a"\nprint(S(a))','print(S("a"*2))','print(S(open("MUST_NOT_EXIST","w")))','print(S("a",open("MUST_NOT_EXIST","w")))','print(S("a").slugify())',
'def f()->None:\n    print(S("a"))\nf()','print(S('+repr('a'*65537)+'))']]
BAD += ['from django.utils.text import *\n','from django.utils.text import capfirst\n','from django import slugify\n','import django\nprint(django.utils.text.slugify("a"))\n','from django.utils.text import slugify as print\n']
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
 assert members==3714
 with tempfile.TemporaryDirectory(prefix='django-conformance-') as tmp:
  d=P.Path(tmp);src=d/'test.py';rs=d/'test.rs';exe=d/'test'
  launcher='import runpy,sys,importlib.metadata,socket;sys.path.insert(0,sys.argv[1]);import django,asgiref,sqlparse,django.utils.text;assert all(m.__file__.startswith(sys.argv[1]+"/") for m in (django,asgiref,sqlparse));assert importlib.metadata.version("django")=="5.2.20" and importlib.metadata.version("asgiref")=="3.14.0" and importlib.metadata.version("sqlparse")=="0.6.1";socket.socket=lambda *a,**k:(_ for _ in ()).throw(AssertionError("network forbidden"));runpy.run_path(sys.argv[2],run_name="__main__")'
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  rng=random.Random(296)
  cases=['','---','____','_ - _,!','Hello World','A!B','A-! - B','_!-_','a\x1cB\x1f C','A\x00B']+[chr(i) for i in range(128)]+['a'+chr(i)+'B' for i in range(128)]
  cases+=[''.join(chr(rng.randrange(128)) for _ in range(rng.randrange(512))) for _ in range(256)]
  cases+=['a'*65536,'A! -_'*13107+'A',' ' * 65536,'_'*65536]
  sources=[SAMPLE]
  for i in range(0,len(cases),64):
   b=cases[i:i+64]
   sources.append(HEAD+''.join(f'print({NAMES[(i+j)%4]}({s!r}{["",",False",",allow_unicode=False"][(i+j)%3]}))\n' for j,s in enumerate(b)))
  all_out=bytearray()
  for s in sources:
   src.write_text(s);r=run([sys.executable,'-I','-c',launcher,ref/'site',src],d);assert r.returncode==0 and not r.stderr,r
   all_out.extend(r.stdout)
   c=run([sys.executable,'-I',converter,src,'-o',rs],d);assert c.returncode==0,c.stderr
   assert b'py_django::slugify' in rs.read_bytes()
   for flags in ([],['-O']):
    c=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',exe],d);assert c.returncode==0,c.stderr
    q=run([exe],d,env);assert q.returncode==0 and not q.stderr and q.stdout==r.stdout,(q.stdout[:200],r.stdout[:200],q.stderr)
  for s in BAD:
   src.write_text(s)
   for mode in ('stdout','fresh','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    c=run([sys.executable,'-I',converter,src]+([] if mode=='stdout' else ['-o',rs]),d)
    assert c.returncode!=0 and not c.stdout and not(d/'MUST_NOT_EXIST').exists(),(s[:200],c)
    assert rs.read_bytes()==b'// keep\n' if mode=='old' else not rs.exists()
  print(len(cases),'actual ASCII workflows',len(sources)*2,'native bins',len(all_out.splitlines()),'stdout lines',len(all_out),'B sha',hashlib.sha256(all_out).hexdigest(),len(BAD)*3,'atomic rejects',members,'pinned members')
if __name__=='__main__':main()
