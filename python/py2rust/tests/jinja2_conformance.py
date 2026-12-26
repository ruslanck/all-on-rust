"""Pinned Jinja2 3.1.6 restricted autoescaped static template rendering."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path,PurePosixPath
PINS={
 'jinja2': '85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67',
 'markupsafe': '8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581',
}
ROOT=Path(__file__).resolve().parents[1]
HEADER='import jinja2\nimport jinja2 as J\nfrom jinja2 import Environment as E\n'
def expr(template,name,ctor='E'):
 return f'{ctor}(autoescape=True).from_string({template!r}).render(name={name!r})'
def docs():
 yield from [('', ''),('plain','<>&\'"'),('{{ name }}','<>&\'"'),('hello {{ name }} / {{ name }}!', '{{ unsafe }}'),
             ('CR\r\nLF\r\n','\r\n'),('\r\n','x'),('\n\n','x'),('Привет\t{{ name }}\r', '你好 🦀'),
             ('L\uFEFF\uFFFF\U0010ffff','\x00\x01\x7f\x85\r\n'),
             ('{{ name }}\n',''),('a'*65536,''),('{{ name }}','x'*65536),
             ('{{ name }}'*256,'&'*819),('{{ name }}'*256,'x'*4096),
             ('{{ name }}'+'x'*65526,'y'),('A & B \' C " D','&amp;'),
             ('\u00a0\u2028\u2029{{ name }}','\u00a0\u2028\u2029')]
 rng=random.Random(1812026)
 body=['hello','Привет','中','🦀','\r','\n','\r\n','\t','&','"','\'','\u2028','\u00a0','\uFFFF','/','=','%','#']
 names=['<','>','&','"',"'","{{ name }}","{% raw %}",'\x00','\n','\r','\t','\u0085','é','🦀','\uFFFF']
 for _ in range(600):
  t=''.join(rng.choice(body+['{{ name }}']*4) for _ in range(rng.randrange(0,40)))
  n=''.join(rng.choice(names) for _ in range(rng.randrange(0,40)))
  yield t,n
def atomic_statements():
 base='E(autoescape=True).from_string("{{ name }}")'
 return [
 'E().from_string("{{ name }}").render(name="x")',
 'E(autoescape=False).from_string("{{ name }}").render(name="x")',
 'E(autoescape=1).from_string("{{ name }}").render(name="x")',
 'E(True).from_string("{{ name }}").render(name="x")',
 'E(autoescape=True,loader=None).from_string("{{ name }}").render(name="x")',
 'E(**{"autoescape":True}).from_string("{{ name }}").render(name="x")',
 'E(autoescape=True)','E(autoescape=True).from_string("{{ name }}")',
 'E(autoescape=True).get_template("x").render(name="x")',
 'E(autoescape=True).from_string(b"x").render(name="x")',
 'E(autoescape=True).from_string("x"+"y").render(name="x")',
 'E(autoescape=True).from_string(source="x").render(name="x")',
 'E(autoescape=True).from_string("x",{}).render(name="x")',
 'E(autoescape=True).from_string("x",globals={}).render(name="x")',
 'E(autoescape=True).from_string(open("MUST_NOT_EXIST","w")).render(name="x")',
 'E(autoescape=True).from_string("\\ud800").render(name="x")',
 base+'.render()',base+'.render("x")',base+'.render({"name":"x"})',base+'.render(who="x")',
 base+'.render(name=1)',base+'.render(name=True)',base+'.render(name=None)',base+'.render(name=b"x")',
 base+'.render(name="x",other="y")',base+'.render(**{"name":"x"})',base+'.render(name="\\ud800")',
 base+'.render(name=open("MUST_NOT_EXIST","w"))',base+'.generate(name="x")',
 'from jinja2 import *','from jinja2 import Template','import jinja2 as print',
 'from jinja2 import Environment as __builtins__','J=2','E=2',
 'x="x"\nE(autoescape=True).from_string(x).render(name="x")',
 'x=True\nE(autoescape=x).from_string("{{ name }}").render(name="x")',
 expr('x'*65537,'x'),expr('ё'*32769,'x')]
def runtime_docs():
 yield from [(x,'x') for x in ('{{name}}','{{  name }}','{{ other }}','{{ name|safe }}','{{ name.x }}','{{ name() }}','{{ 1+2 }}','{% if name %}x{% endif %}','{#comment#}','{','}','{{ name }}}','{{{ name }}','{{- name -}}','<p>','x>y','\x00','\x1f','\x7f','\x85','{{ name }}'*257)]
 yield '{{ name }}','x'*65537
 yield '', 'x'*65537
 yield '{{ name }}'*256,'x'*4097
 yield '{{ name }}'*256,'&'*820
 yield '{{ name }}'*256+'x','x'*4096
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--markupsafe',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheels={'jinja2':args.reference.resolve(),'markupsafe':args.markupsafe.resolve()}
 for name,p in wheels.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[name]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-jinja2-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  ref=folder/'reference';ref.mkdir()
  for name,p in wheels.items():
   with zipfile.ZipFile(p) as z:
    for member in z.namelist():
     if member.startswith(name+'/') and '..' not in PurePosixPath(member).parts:
      z.extract(member,ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import jinja2,markupsafe,markupsafe._speedups,sys; assert jinja2.__version__=='3.1.6'; assert all(sys.argv[1] in m.__file__ for m in (jinja2,markupsafe,markupsafe._speedups))",str(ref)],refenv);require(probe)
  values=list(docs())
  for start in range(0,len(values),24):
   snippets=[]
   for j,(t,n) in enumerate(values[start:start+24]):
    snippets.append('print('+expr(t,n,['jinja2.Environment','J.Environment','E'][j%3])+',end="")')
   snippets.append('name="<>&"\nprint(E(autoescape=True).from_string("Hi {{ name }}").render(name=name),end="")\n')
   src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want)
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_jinja2' in rust.read_bytes()
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got)
    assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(values[start:start+24])+1
  for t,n in runtime_docs():
   statement='print('+expr(t,n)+',end="")'
   src.write_text(HEADER+statement+'\n');require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and b'Jinja2 subset template error' in r.stderr,(statement[:100],r.returncode,r.stderr)
    bad+=1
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
  for decl in ('import jinja2\n','import jinja2 as J\n','from jinja2 import Environment\n','from jinja2 import Environment as E\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_jinja2' not in got.stdout
 print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
