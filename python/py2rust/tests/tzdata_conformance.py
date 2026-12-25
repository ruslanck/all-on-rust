"""Pinned tzdata package-resource conformance; never install a wheel or read arbitrary paths."""
import argparse,hashlib,os,pathlib,shutil,subprocess,sys,tempfile,zipfile
SHA="0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec"
RESOURCE_SHA="fddce1e648a1732ac29afd9a16151b2973cdf082e7ec0c690f7e42be6b598b93"
PREFIX='import tzdata as Z\nfrom importlib.resources import files as F\n'
Q="F(Z).joinpath('zoneinfo/UTC').read_bytes()"
REJECTS=[
 "print(Z)", "print(Z.__version__)", "print(F)", "print(F())", "print(F(Z))",
 "x=F(Z).joinpath('zoneinfo/UTC')", "print(F(Z).joinpath('zoneinfo/UTC'))",
 "print(F(Z).joinpath('zoneinfo/UTC').read_text())",
 "print(F(Z).joinpath('zoneinfo/UTC').open())",
 "print(F(Z).joinpath('zoneinfo/UTC').is_file())",
 "print(F(Z).joinpath('zoneinfo/UTC').read_bytes(1))",
 "print(F(Z).joinpath('zoneinfo/UTC').read_bytes(x=1))",
 "print(F(Z).joinpath('zoneinfo/UTC').read_bytes(*[]))",
 "print(F(Z).joinpath('zoneinfo/UTC').read_bytes(**{}))",
 "print(F(Z).joinpath('zoneinfo','UTC').read_bytes())",
 "print(F(Z).joinpath(path='zoneinfo/UTC').read_bytes())",
 "print(F(Z).joinpath(*['zoneinfo/UTC']).read_bytes())",
 "print(F(Z).joinpath('zoneinfo/Etc/UTC').read_bytes())",
 "print(F(Z).joinpath('zoneinfo/../zoneinfo/UTC').read_bytes())",
 "print(F(Z).joinpath('/tmp/MUST_NOT_EXIST').read_bytes())",
 "print(F(Z).joinpath('zoneinfo\\\\UTC').read_bytes())",
 "print(F(Z).joinpath('zoneinfo/UTC\\x00').read_bytes())",
 "print(F(Z).joinpath('zoneinfo/UTC' + '').read_bytes())",
 "p='zoneinfo/UTC'\nprint(F(Z).joinpath(p).read_bytes())",
 "print(F('tzdata').joinpath('zoneinfo/UTC').read_bytes())",
 "print(F(None).joinpath('zoneinfo/UTC').read_bytes())",
 "print(F(package=Z).joinpath('zoneinfo/UTC').read_bytes())",
 "print(F(Z, Z).joinpath('zoneinfo/UTC').read_bytes())",
 "print(F(*[Z]).joinpath('zoneinfo/UTC').read_bytes())",
 "print(F(open('MUST_NOT_EXIST','w')).joinpath('zoneinfo/UTC').read_bytes())",
 "Z=1\nprint("+Q+")", "F=1\nprint("+Q+")",
 "def wrong(Z: int)->bytes:\n    return "+Q+"\nprint(wrong(1))",
 "def wrong(F: int)->bytes:\n    return "+Q+"\nprint(wrong(1))",
 "import tzdata as print", "from importlib.resources import files as __annotations__",
 "from importlib import resources as len","import importlib.resources as int",
 "import importlib.resources as __builtins__","from tzdata import files",
 "from importlib import import_module", "from importlib.resources import as_file",
 "from importlib.resources import *", "import importlib.metadata",
 "import tzdata.zoneinfo","print(Z.files(Z).joinpath('zoneinfo/UTC').read_bytes())",
]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference.resolve()
 assert hashlib.sha256(ref.read_bytes()).hexdigest()==SHA
 with zipfile.ZipFile(ref) as z:
  resource=z.read('tzdata/zoneinfo/UTC')
  assert len(resource)==111 and hashlib.sha256(resource).hexdigest()==RESOURCE_SHA
  licenses=[z.read(n).decode().splitlines() for n in ('tzdata-2026.6.dist-info/licenses/LICENSE','tzdata-2026.6.dist-info/licenses/licenses/LICENSE_APACHE')]
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(ref),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-tzdata-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src):
   nonlocal runs,outbytes
   path.write_text(src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   code=rs.read_text();assert 'mod py_tzdata' in code and RESOURCE_SHA in code
   for lic in licenses:
    assert all('// '+line in code for line in lic), 'license notices missing'
   expected=run([sys.executable,'-S',path],d,python_env);assert expected.returncode==0 and not expected.stderr,expected.stderr
   path.unlink()
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    assert (got.returncode,got.stdout,got.stderr)==(expected.returncode,expected.stdout,expected.stderr),(src[:100],got.stderr,expected.stderr)
    runs+=1;outbytes+=len(got.stdout)
  for imp,expr in (
   ('import tzdata\nimport importlib.resources\n','importlib.resources.files(tzdata)'),
   ('import tzdata as Z\nimport importlib.resources as R\n','R.files(Z)'),
   ('import tzdata as Z\nfrom importlib import resources as R\n','R.files(Z)'),
   ('import tzdata as Z\nfrom importlib import resources\n','resources.files(Z)'),
   ('import tzdata\nfrom importlib.resources import files\n','files(tzdata)'),
   (PREFIX,'F(Z)'),
  ):
   a=expr+".joinpath('zoneinfo/UTC').read_bytes()"
   both(imp+f'def get()->bytes:\n    return {a}\na=get()\nb={a}\nprint(a,b,len(a),bool(a),a==b)\nprint(a=={resource!r})\nprint(a[0],a[-1],len(b))\nprint(False and bool({a}))\nprint(True or bool({a}))\n')
  for src in REJECTS:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and b'Traceback' not in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
   rs.unlink()
   tr=run([sys.executable,converter,path,'-o',rs],d);assert tr.returncode!=0 and not tr.stdout and not rs.exists();atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import tzdata\n','import tzdata as Z\n','import importlib.resources\n','from importlib.resources import files\n','from importlib import resources as R\n',PREFIX):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_tzdata' not in got.stdout;unused+=1
 print(f'PASS tzdata: {runs} reference binary runs, {outbytes} exact stdout bytes, {atomic} atomic rejects, {unused} unused imports, all 111 resource bytes checked')
if __name__=='__main__':main()
