"""Pinned dateparser valid Gregorian complete-date subset; offline reference wheels."""
import argparse,calendar,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile,zipfile

WHEELS={
    'dateparser-1.5.1-py3-none-any.whl':'1d312d2dbc3cddd61fe96d336af733b54bd01d7beb5657a432c7d1c2a144a5c8',
    'python_dateutil-2.9.0.post0-py2.py3-none-any.whl':'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427',
    'six-1.17.0-py2.py3-none-any.whl':'4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274',
    'pytz-2026.6-py2.py3-none-any.whl':'7fed3fee8fd6bd4a2b7b75a8d56021d0624127bf69bd5691f115db929ac570b3',
    'tzdata-2026.6-py2.py3-none-any.whl':'0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec',
    'regex-2026.1.15-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl':'c32bef3e7aeee75746748643667668ef941d28b003bfc89994ecf09a10f7a1b5',
    'tzlocal-5.3.1-py3-none-any.whl':'eb1a66c3ef5847adf7a834f1be0800581b683b5608e74f86ecbcef8ab91bb85d',
}
PREFIX='import dateparser\nimport dateparser as DP\nfrom dateparser import parse as D\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference-dir',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference_dir.resolve()
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8','TZ':'UTC'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-dateparser-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs';refdir=d/'ref';refdir.mkdir()
  for name,sha in WHEELS.items():
   wheel=ref/name
   assert hashlib.sha256(wheel.read_bytes()).hexdigest()==sha,name
   with zipfile.ZipFile(wheel) as z:
    assert all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in z.namelist())
    z.extractall(refdir)
  python_env={**native,'PYTHONPATH':str(refdir),'PYTHONUTF8':'1'}
  def both(src,err=None):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_dateparser' in rs.read_bytes()
   ref=run([sys.executable,'-S',path],d,python_env) if err is None else None
   if err is None:assert ref.returncode==0 and not ref.stderr,ref.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if err is None:
     assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(src[:100],got.stderr,ref.stderr);runs+=1;outbytes+=len(got.stdout)
    else:
     assert got.returncode!=0 and err in got.stderr and not got.stdout,got.stderr
     runtime+=1
  both("""def val(s: str)->str:
    print("evaluated",s)
    return s
x=D(val("2024-02-29"), languages=["en"]).isoformat()
print(x, len(x), str(x))
print(DP.parse("0001-01-01", languages=["en"]).isoformat())
print(dateparser.parse("9999-12-31", languages=["en"]).isoformat())
print(D("2000-02-29", languages=["en"]).isoformat())
print(False and bool(D(val("invalid"), languages=["en"]).isoformat()))
print(True or bool(D(val("invalid"), languages=["en"]).isoformat()))
if False:
    print(D(val("invalid"), languages=["en"]).isoformat())
""")
  rng=random.Random(144)
  for batch in range(10):
   lines=[]
   for i in range(65):
    y=rng.choice([1,4,99,100,400,1900,2000,2024,9999,rng.randint(1,9999)])
    m=rng.randint(1,12);d_=rng.randint(1,calendar.monthrange(y,m)[1])
    v=f'{y:04}-{m:02}-{d_:02}'
    lines.append(f'print({rng.choice(["D","DP.parse","dateparser.parse"])}({v!r}, languages=["en"]).isoformat())')
   both('\n'.join(lines)+'\n')
  for s in ['0000-01-01','2024-00-01','2024-13-01','2024-01-00','2023-02-29','1900-02-29','2024-04-31','2024-12-32',
            '','2024-01','20240101','2024-001','2024-W01-1','2024','2024-1-01','+2024-01-01','２０２４-01-01','2024-01-01\x00','2024-01-01\n','yesterday','x'*4096]:
   both(f'print(D({s!r}, languages=["en"]).isoformat())\n',b'in supported subset')
  for src in ['stored=D("2024-01-01",languages=["en"])','print(D)','D()',
    'D(1,languages=["en"]).isoformat()','D(True,languages=["en"]).isoformat()',
    'D(b"2024-01-01",languages=["en"]).isoformat()','D("2024-01-02").isoformat()',
    'D("2024-01-02",languages=["ru"]).isoformat()','D("2024-01-02",languages=["en","es"]).isoformat()',
    'D("2024-01-02",languages=("en",)).isoformat()','D("2024-01-02",languages="en").isoformat()',
    'D("2024-01-02",languages=[]).isoformat()','D("2024-01-02",languages=["en"],settings={}).isoformat()',
    'D("2024-01-02",languages=["en"],date_formats=["%Y-%m-%d"]).isoformat()',
    'D(*["2024-01-02"],languages=["en"]).isoformat()','D("2024-01-02",**{"languages":["en"]}).isoformat()',
    'D("2024-01-02",languages=["en"]).isoformat(" ")',
    'D("2024-01-02",languages=["en"]).isoformat(timespec="seconds")',
    'D("2024-01-02",languages=["en"]).strftime("%Y")','D("2024-01-02",languages=["en"]).year',
    'D("2024-01-02",languages=["en"]).isoformat','from dateparser import *',
    'from dateparser import DateDataParser','from dateparser.search import search_dates',
    'import dateparser as print','from dateparser import parse as __annotations__',
    'D=2','D(open("MUST_NOT_EXIST","w"),languages=["en"]).isoformat()',
    'D(None,languages=["en"]).isoformat()','D("2024-01-02",languages=["en"]).isoformat(*[])']:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import dateparser\n','import dateparser as DP\n','from dateparser import parse\n','from dateparser import parse as D\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_dateparser' not in got.stdout;unused+=1
 print(f'PASS dateparser: {runs} reference binary runs, {outbytes} exact stdout bytes, {atomic} atomic rejects, {runtime} runtime scope rejects, {unused} unused imports, 650 random dates')
if __name__=='__main__':main()
