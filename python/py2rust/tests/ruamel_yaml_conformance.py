"""Offline conformance for ruamel.yaml 0.19.1 restricted safe YAML 1.2 scalars.

Only synthetic inputs run on the SHA-pinned official pure Python wheel.
No package installation or evaluation of user-supplied Python/YAML.
"""
import argparse, hashlib, os, pathlib, random, shutil, subprocess, sys, tempfile, zipfile
SHA='27592957fedf6e0b62f281e96effd28043345e0e66001f97683aa9a40c667c93'
PREFIX='from ruamel.yaml import YAML as C\n'
CALL='C(typ="safe").load'
VALID=['0','-0','+0','42','-42','012','-012','+0003','0'*4096,'+0'*0+'0'*4095+'1',str(2**127-1),str(-2**127),'true','True','TRUE','false','False','FALSE','null','Null','NULL','~','yes','Yes','YES','no','No','NO','on','On','ON','off','Off','OFF','NuLl','TRue','FaLSE','alphabet','a  b','true false','a'*4096,'a'+' '*4094+'b']
BAD=['',' ',' yes','yes ','a\nb','a\rb','a\tb','а','a\x00','a\x7f','１２','0x10','0o10','0b10','12_3','1.2','1e2','2024-01-02','"hi"',"'hi'",'a # x','[1, 2]','{x: 1}','x: 1','&a yes','*a','!!str yes','!thing yes','%YAML 1.1','---','...','a-b','a_b','a1','+','-','.',str(2**127),str(-2**127-1),'a'*4097,'0'*4097]
REJECTS=['stored=C(typ="safe")','print(C)','print(C().load("yes"))','print(C(typ="unsafe").load("yes"))','print(C(typ="rt").load("yes"))','print(C(typ="safe",pure=True).load("yes"))','print(C("safe").load("yes"))','print(C(typ="safe").load())','print(C(typ="safe").load("a","b"))','print(C(typ="safe").load(stream="yes"))','print(C(typ="safe").load_all("yes"))','print(C(typ="safe").dump("yes"))','x="yes"\nprint(C(typ="safe").load(x))','print(C(typ="safe").load(open("MUST_NOT_EXIST","w")))','print(C(typ="safe").load(123))','print(C(typ="safe").load(b"a"))','print(C(typ="safe").load(**{}))','print(C(typ="safe").load(*["yes"]))','from ruamel.yaml import *','from ruamel import other','import ruamel','import ruamel.yaml as print','from ruamel.yaml import YAML as __annotations__','C=7','print(C(typ="safe").load(f"yes"))','print(C(typ="safe").load("y"+"es"))','print(C(typ="safe").load("yes",**{}))','print(C(**{"typ":"safe"}).load("yes"))','print(C(typ="safe").load("!!python/object/apply:os.system [MUST_NOT_EXIST]"))']
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 ref=o.reference.resolve();assert hashlib.sha256(ref.read_bytes()).hexdigest()==SHA
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 env={'PATH':'','LC_ALL':'C.UTF-8','TZ':'UTC','PYTHONDONTWRITEBYTECODE':'1'}
 def run(cmd,d,e=env):return subprocess.run(list(map(str,cmd)),cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
 binaries=outbytes=atomic=inert=0
 with tempfile.TemporaryDirectory(prefix='aor-ruamel-') as td:
  d=pathlib.Path(td);chart=d/'reference';chart.mkdir()
  with zipfile.ZipFile(ref) as z:z.extractall(chart)
  oracle_env={**env,'PYTHONPATH':str(chart),'PYTHONUTF8':'1'}
  test=d/'test.py';rs=d/'test.rs';exe=d/'test'
  def positive(code):
   nonlocal binaries,outbytes
   test.write_text(code,encoding='utf-8');tr=run([sys.executable,converter,test,'-o',rs],d);assert tr.returncode==0,tr.stderr
   assert b'mod py_ruamel' in rs.read_bytes()
   oracle=run([sys.executable,'-S',test],d,oracle_env);assert oracle.returncode==0 and not oracle.stderr,oracle.stderr
   test.unlink()
   for flags in ([],['-O']):
    built=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**env,'PATH':os.environ.get('PATH','')});assert built.returncode==0,built.stderr
    actual=run([exe],d);assert (actual.returncode,actual.stdout,actual.stderr)==(oracle.returncode,oracle.stdout,oracle.stderr),(actual.stderr,oracle.stderr)
    binaries+=1;outbytes+=len(actual.stdout)
  for imp,ctor in [('import ruamel.yaml','ruamel.yaml.YAML'),('import ruamel.yaml as R','R.YAML'),('from ruamel.yaml import YAML','YAML'),('from ruamel.yaml import YAML as C','C'),('from ruamel import yaml as R','R.YAML'),('from ruamel import yaml','yaml.YAML')]:
   f=ctor+'(typ="safe").load';positive(imp+'\n'+''.join(f'print({f}({t!r}))\n' for t in VALID))
  rng=random.Random(147);vals=[str(rng.randrange(-(2**127),2**127)) for _ in range(500)];vals += [' '.join(''.join(rng.choices('abcdefghXYZ',k=rng.randrange(1,20))) for _ in range(rng.randrange(1,6))) for _ in range(200)]
  positive(PREFIX+''.join(f'print({CALL}({t!r}))\n' for t in vals))
  positive(PREFIX+'''x=C(typ="safe").load("-010")
y=C(typ="safe").load("true")
z=C(typ="safe").load("yes")
print(x+12,y and False,z+" indeed",len(z))
print(C(typ="safe").load("null"))
print(C(typ="safe").load("NULL")==None)
''')
  for stmt in REJECTS+[f'print({CALL}({t!r}))' for t in BAD]:
   test.write_text(PREFIX+stmt+'\n',encoding='utf-8')
   for mode in ('stdout','fresh','existing'):
    if rs.exists():rs.unlink()
    if mode=='existing':rs.write_bytes(b'unchanged')
    got=run([sys.executable,converter,test]+(['-o',rs] if mode!='stdout' else []),d)
    assert got.returncode!=0 and not got.stdout and b'error:' in got.stderr,(stmt[:100],got.stderr)
    assert (not rs.exists() if mode!='existing' else rs.read_bytes()==b'unchanged') and not (d/'MUST_NOT_EXIST').exists(),stmt[:100]
    atomic+=1
  test.write_text('print(1)\n');base=run([sys.executable,converter,test],d);assert base.returncode==0
  for imp in ['import ruamel.yaml','import ruamel.yaml as R','from ruamel.yaml import YAML','from ruamel import yaml']:
   test.write_text(imp+'\nprint(1)\n');got=run([sys.executable,converter,test],d);assert got.returncode==0 and got.stdout==base.stdout and b'mod py_ruamel' not in got.stdout;inert+=1
 print(f'PASS ruamel.yaml 0.19.1: {binaries} reference binary runs, {outbytes} exact stdout bytes, {atomic} atomic rejects, {inert} unused imports')
if __name__=='__main__':main()
