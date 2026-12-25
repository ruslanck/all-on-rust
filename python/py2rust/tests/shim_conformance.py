"""Pinned pytz-deprecation-shim UTC offset conformance; pure wheels, no installation."""
import argparse,calendar,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile
WHEELS={
'pytz_deprecation_shim-0.1.0.post0-py2.py3-none-any.whl':'8314c9692a636c8eb3bda879b9f119e350e93223ae83e70e80c31675a0fdc1a6',
'tzdata-2026.6-py2.py3-none-any.whl':'0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec'}
PREFIX='import pytz_deprecation_shim\nimport pytz_deprecation_shim as S\nfrom pytz_deprecation_shim import timezone as T\nfrom datetime import datetime as D, UTC, timezone as TZ\n'
INVALID=[
('D(0,1,1)','year 0 is out of range'),('D(-2147483648,1,1)','year -2147483648 is out of range'),('D(2147483647,1,1)','year 2147483647 is out of range'),
('D(10000,0,0)','year 10000 is out of range'),('D(1,-1,1)','month must be in 1..12'),('D(2024,13,1)','month must be in 1..12'),
('D(1900,2,29)','day is out of range for month'),('D(2024,4,31)','day is out of range for month'),('D(2024,1,0)','day is out of range for month'),
('D(2024,1,1,-1)','hour must be in 0..23'),('D(2024,1,1,24)','hour must be in 0..23'),
('D(2024,1,1,0,60)','minute must be in 0..59'),('D(2024,1,1,0,0,60)','second must be in 0..59'),
('D(2024,1,1,0,0,0,-1)','microsecond must be in 0..999999'),('D(2024,1,1,0,0,0,1000000)','microsecond must be in 0..999999'),
('D(2024,1,1,fold=-1)','fold must be either 0 or 1'),('D(2024,1,1,fold=2)','fold must be either 0 or 1')]
REJECTS=[
"print(T('UTC'))","print(T())","print(T('UTC', None).utcoffset(None))","print(T(key='UTC').utcoffset(None))",
"print(T('GMT').utcoffset(None))","print(T('Europe/Paris').utcoffset(None))","print(T('U'+'TC').utcoffset(None))",
"print(T('UTC').utcoffset())","print(T('UTC').utcoffset(dt=None))","print(T('UTC').utcoffset(3))","print(T('UTC').utcoffset(True))",
"print(T('UTC').utcoffset(D(1,1,True)))","print(T('UTC').utcoffset(D(1,1,1,fold=1+0)))",
"print(T('UTC').utcoffset(D(1,1,1,tzinfo=TZ)))","print(T('UTC').utcoffset(D(1,1,1,0,0,0,0,UTC)))",
"print(T('UTC').utcoffset(D(2147483648,1,1)))","print(T('UTC').utcoffset(D(1,1,1,day=1)))",
"print(T('UTC').utcoffset(D(1,1)))","print(T('UTC').utcoffset(D(1,1,1,foo=0)))",
"print(T('UTC').utcoffset(D(1,1,1,tzinfo=TZ(open('MUST_NOT_EXIST','w')))))",
"print(T('UTC').utcoffset(D(1,1,1, microsecond=1+1)))",
"print(T('UTC').utcoffset(D(*[1,1,1])))","print(T('UTC').utcoffset(*[None]))",
"print(T('UTC').dst(None))","print(T('UTC').localize(D(1,1,1)))","print(T('UTC').key)",
"print(T('UTC').utcoffset(None).total_seconds(0))","print(T('UTC').utcoffset(None).foo)",
"print(T('UTC').utcoffset(None)[0])","print(T('UTC').utcoffset(None)+1)",
"from pytz_deprecation_shim import *","from pytz_deprecation_shim import UTC",
"from pytz_deprecation_shim import timezone as print","import pytz_deprecation_shim as __annotations__",
"import pytz_deprecation_shim._impl","T=2","print(T('UTC').utcoffset(open('MUST_NOT_EXIST','w')))",
"__annotations__=T('UTC').utcoffset(None)"]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference-dir',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference_dir.resolve()
 for n,h in WHEELS.items():assert hashlib.sha256((ref/n).read_bytes()).hexdigest()==h,n
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':os.pathsep.join(str(ref/n) for n in WHEELS),'PYTHONUTF8':'1','PYTHONWARNINGS':'always'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-shim-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src,err=None):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_zoneinfo' in rs.read_bytes()
   refp=run([sys.executable,'-S',path],d,python_env)
   if err is None:assert refp.returncode==0 and not refp.stderr,refp.stderr
   else:assert refp.returncode!=0 and refp.stderr.splitlines()[-1]==err,refp.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if err is None:
     assert (got.returncode,got.stdout,got.stderr)==(refp.returncode,refp.stdout,refp.stderr),(src[:100],got.stderr,refp.stderr);runs+=1;outbytes+=len(got.stdout)
    else:
     assert got.returncode!=0 and got.stderr.rstrip().endswith(err) and got.stdout==refp.stdout,got.stderr
     runtime+=1
  both("""a=T('UTC').utcoffset(None)
b=S.timezone('UTC').utcoffset(D(2024,2,29,tzinfo=UTC,fold=1))
print(a, str(b), bool(a), not a, a==b, a!=b, a<b, a<=b, a>b, a>=b)
print(a.days,a.seconds,a.microseconds,a.total_seconds(),b.total_seconds()+1.0,f"{b}")
print(pytz_deprecation_shim.timezone('UTC').utcoffset(D(year=2000,day=29,month=2,tzinfo=TZ.utc,fold=0)))
print(T('UTC').utcoffset(D(1,1,1)))
print(T('UTC').utcoffset(D(9999,12,31,23,59,59,999999)))
print(False and bool(T('UTC').utcoffset(D(0,1,1))))
print(True or bool(T('UTC').utcoffset(D(0,1,1))))
if False:
    print(T('UTC').utcoffset(D(0,1,1)))
""")
  rng=random.Random(141)
  for batch in range(10):
   lines=[]
   for i in range(70):
    y=rng.choice([1,4,100,400,1900,2000,2024,9999,rng.randint(1,9999)])
    m=rng.randint(1,12);day=rng.randint(1,calendar.monthrange(y,m)[1])
    h=rng.randint(0,23);mi=rng.randint(0,59);ss=rng.randint(0,59);us=rng.randint(0,999999)
    tz=rng.choice(['','tzinfo=None,','tzinfo=UTC,','tzinfo=TZ.utc,'])
    expr=f"D({y},{m},{day},{h},{mi},{ss},{us},{tz}fold={rng.randrange(2)})"
    call=f"{rng.choice(['T','S.timezone','pytz_deprecation_shim.timezone'])}('UTC').utcoffset({expr})"
    lines.append(f'print({call},{call}.total_seconds())')
   both('\n'.join(lines)+'\n')
  for expr,msg in INVALID:
   both(f'print("before")\nprint(T("UTC").utcoffset({expr}))\n',f'ValueError: {msg}'.encode())
  for src in REJECTS:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import pytz_deprecation_shim\n','import pytz_deprecation_shim as S\n','from pytz_deprecation_shim import timezone\n','from pytz_deprecation_shim import timezone as T\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_zoneinfo' not in got.stdout;unused+=1
 print(f'PASS shim: {runs} reference binary runs, {outbytes} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports, 700 random dates; warning stderr exact empty')
if __name__=='__main__':main()
