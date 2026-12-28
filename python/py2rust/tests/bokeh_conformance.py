"""Synthetic reference comparison for Bokeh ColumnDataSource native projections."""
import argparse,hashlib,importlib.metadata as md,json,os,pathlib as P,random,subprocess as sp,sys,tarfile,tempfile,zipfile
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
pins={
 'bokeh-3.10.2-py3-none-any.whl':'511f0c3ecbd396012b65b677826c92ccfa4e951a25484da068fed46b1183b154',
 'jinja2-3.1.6-py3-none-any.whl':'85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67',
 'markupsafe-3.0.3.tar.gz':'722695808f4b6457b320fdc131280796bdceb04ab50fe1795cd540799ebe1698',
}
narsha='0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6'
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--reference-dir',required=True,type=P.Path)
 ap.add_argument('--narwhals-wheel',required=True,type=P.Path)
 ap.add_argument('--converter',default=P.Path(__file__).resolve().parents[1]/'py2rust.py',type=P.Path)
 ap.add_argument('--rustc',default='rustc')
 args=ap.parse_args();ref=args.reference_dir.resolve();wheel=args.narwhals_wheel.resolve();conv=args.converter.resolve()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 assert sha(wheel)==narsha
 for name,h in pins.items():assert sha(ref.parent/name)==h,(name,'archive digest')
 # Verify extracted dependency files against the exact standalone source archives.
 for name in ('bokeh-3.10.2-py3-none-any.whl','jinja2-3.1.6-py3-none-any.whl'):
  with zipfile.ZipFile(ref.parent/name) as z:
   expected={i.filename for i in z.infolist() if not i.is_dir()}
   for path in expected:assert (ref/path).read_bytes()==z.read(path),path
   package='bokeh' if name.startswith('bokeh') else 'jinja2'
   assert {str(p.relative_to(ref)) for p in (ref/package).rglob('*') if p.is_file() and '__pycache__' not in p.parts}=={p for p in expected if p.startswith(package+'/')}
 with tarfile.open(ref.parent/'markupsafe-3.0.3.tar.gz') as t:
  members=[m for m in t.getmembers() if m.isfile() and 'src/markupsafe/' in m.name and m.name.endswith('.py')]
  for m in members:assert (ref/'markupsafe'/P.Path(m.name).name).read_bytes()==t.extractfile(m).read()
  assert {p.name for p in (ref/'markupsafe').iterdir() if p.is_file()}=={P.Path(m.name).name for m in members}
 # Reference process uses explicitly pinned local runtime deps; no installation or browser.
 env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
 env.update(PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',PYTHONUTF8='1')
 refenv=env|{'PYTHONPATH':os.pathsep.join(map(str,(ref,wheel)))}
 native={'PATH':'/nonexistent','LC_ALL':'C.UTF-8'}
 H='import bokeh.models as B\nimport bokeh.models\nfrom bokeh import models as M\nfrom bokeh.models import ColumnDataSource as C\n'
 rng=random.Random(256);stats=dict(runs=0,bytes=0,atomic=0,runtime=0,unused=0)
 def run(argv,d,e=env):return sp.run(list(map(str,argv)),cwd=d,env=e,capture_output=True,timeout=140,stdin=sp.DEVNULL)
 with tempfile.TemporaryDirectory() as td:
  d=P.Path(td)
  ver=run([sys.executable,'-c','import bokeh,importlib.metadata as m,pathlib; assert bokeh.__version__=="3.10.2"; print(bokeh.__file__); print(*(m.version(n) for n in ["numpy","pandas","packaging","Pillow","PyYAML","narwhals","Jinja2"]))'],d,refenv)
  assert ver.returncode==0 and ver.stdout.decode().splitlines()==[str(ref/'bokeh/__init__.py'),'2.3.5 2.2.3 26.4 13.0.0 6.0.3 2.31.0 3.1.6'],ver
  src=d/'t.py';rs=d/'t.rs';binary=d/'t'
  def both(s,error=None):
   src.write_text(H+s);r=run([sys.executable,conv,src,'-o',rs],d);assert r.returncode==0,r.stderr
   assert b'mod py_bokeh' in rs.read_bytes()
   refout=run([sys.executable,src],d,refenv)
   if error is None:assert refout.returncode==0 and not refout.stderr,refout.stderr
   else:assert refout.returncode!=0 and error in refout.stderr,refout.stderr
   for flags in ([],['-O']):
    r=run([args.rustc,'--edition=2021',*flags,rs,'-o',binary],d);assert r.returncode==0,r.stderr
    got=run([binary],d,native)
    if error is None:
     assert (got.returncode,got.stdout,got.stderr)==(refout.returncode,refout.stdout,refout.stderr),(got,refout)
     stats['runs']+=1;stats['bytes']+=len(got.stdout)
    else:
     assert got.returncode!=0 and error in got.stderr and got.stdout==refout.stdout,(got,refout)
     stats['runtime']+=1
  both('''print(C({"z":[1,2],"a":[3,4]}).column_names)
print(C({"z":[1,2],"a":[3,4]}).data["a"])
print(B.ColumnDataSource({"":[]}).column_names)
print(M.ColumnDataSource({}).column_names)
print(bokeh.models.ColumnDataSource({"x":[-170141183460469231731687303715884105728,+170141183460469231731687303715884105727]}).data["x"])
n=C({"a":[1],"A":[2],"b":[3]}).column_names
print(len(n),bool(n),n[-1],n[0],str(n))
print(bool(C({}).column_names),len(C({}).column_names))
print(C({"":[]}).data[""])
''')
  keys=['', 'Z','a','A','a b','a'*128,chr(39),chr(34),chr(92),chr(39)+chr(34)+chr(92)]
  for i in range(3):
   lines=[]
   for j in range(30):
    n=rng.randrange(1,len(keys)+1);m=rng.randrange(0,8)
    data={k:[rng.choice([0,-1,-(1<<127),(1<<127)-1,rng.randint(-10000,10000)]) for _ in range(m)] for k in rng.sample(keys,n)}
    lines.append(f'print(C({data!r}).column_names)')
    lines.append(f'print(C({data!r}).data[{rng.choice(list(data))!r}])')
   both('\n'.join(lines)+'\n')
  data={f'col{i}':list(range(64)) for i in range(64)}
  both(f'print(C({data!r}).column_names)\nprint(C({data!r}).data["col63"])\n')
  both('print(C({"x":[0]}).column_names[1])\n',b'IndexError: list index out of range')
  both('print(C({}).column_names[170141183460469231731687303715884105727])\n',b"IndexError: cannot fit 'int' into an index-sized integer")
  rejects=[
    'print(C())','print(C(data={"x":[1]}).column_names)','print(C({"x":[1],"y":[]}).column_names)',
    'print(C({"x":[1],"x":[2]}).data["x"])','print(C({1:[1]}).column_names)','print(C({"é":[1]}).column_names)',
    'print(C({"x":(1,)}).column_names)','print(C({"x":[True]}).column_names)','print(C({"x":[1.0]}).column_names)',
    'print(C({"x":[1+2]}).column_names)','print(C({"x":[[1]]}).column_names)','print(C({"x":[None]}).column_names)',
    'print(C({"x":[170141183460469231731687303715884105728]}).column_names)','print(C({"x":[--1]}).column_names)',
    'print(C({"x":[open("MUST_NOT_EXIST","w")]}).column_names)','print(C({**{}}).column_names)',
    'print(C({"x":[1]}).data)','print(C({"x":[1]}).data["missing"])','print(C({"x":[1]}).data[0])',
    'print(C({"x":[1]}).length)','print(C({"x":[1]}).column_names[:])',
    'print(C({"x":[1]}).column_names==C({"x":[1]}).column_names)',
    'c=C({"x":[1]})','from bokeh.models import Plot','import bokeh as b','from bokeh import plotting',
    'from bokeh.models import ColumnDataSource as print','from bokeh.models import ColumnDataSource as __annotations__',
    'print(C({'+','.join(repr('k'+str(i))+':[]' for i in range(65))+'}).column_names)',
    'print(C({"x":['+','.join(['1']*4097)+']}).column_names)',
    'print(C({'+repr('x'*129)+':[1]}).column_names)',
    'x="x"\nprint(C({"x":[1]}).data[x])','def f()->str:\n    return C({"x":[1]}).column_names[0]\nprint(f())',
    'n=C({"x":[1]}).column_names\nn[0]="y"','n=C({"x":[1]}).column_names\nn.append("y")',
    'C=1','B=1','print(C({"x":[1]}).column_names is C({"x":[1]}).column_names)',
  ]
  for s in rejects:
   src.write_text(H+s+'\n')
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert r.returncode!=0 and r.stderr and not r.stdout,(s,r)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),s
    assert not (d/'MUST_NOT_EXIST').exists()
    stats['atomic']+=1
  src.write_text('print(1)\n');a=run([sys.executable,conv,src],d)
  src.write_text(H+'print(1)\n');b=run([sys.executable,conv,src],d)
  assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_bokeh' not in b.stdout;stats['unused']+=1
 print(json.dumps(stats), '90 randomized ordered column mappings; exact CPython stdout and error class/message on actual standalone Rust debug/optimized')
if __name__=='__main__':main()
