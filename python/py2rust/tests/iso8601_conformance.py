"""Pinned iso8601 UTC timestamp conformance using the pure wheel without installation."""
import argparse,calendar,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile
WHEEL='iso8601-2.1.0-py3-none-any.whl'
SHA='aac4145c4dcb66ad8b648a02830f5e2ff6c24af20f4f482689be402db2429242'
PREFIX='import iso8601\nimport iso8601 as I\nfrom iso8601 import parse_date as P\n'
ERRORS=[
 ('0000-00-00T99:99:99Z','year 0 is out of range'),
 ('2024-00-01T00:00:00Z','month must be in 1..12'),
 ('2024-13-01T00:00:00Z','month must be in 1..12'),
 ('2024-02-00T00:00:00Z','day is out of range for month'),
 ('2023-02-29T00:00:00Z','day is out of range for month'),
 ('1900-02-29T00:00:00Z','day is out of range for month'),
 ('2024-04-31T00:00:00Z','day is out of range for month'),
 ('2024-01-01T24:00:00Z','hour must be in 0..23'),
 ('9999-12-31T24:00:00+00:00','hour must be in 0..23'),
 ('2024-01-01T99:99:99Z','hour must be in 0..23'),
 ('2024-01-01T00:60:99Z','minute must be in 0..59'),
 ('2024-01-01T00:00:60Z','second must be in 0..59'),
]
OUTSIDE=['','2024-01-01','2024-01-01T00:00:00','2024-01-01T00:00:00+01:00','2024-01-01 00:00:00Z','2024-01-01T00:00:00.1234567Z','2024-01-01T00:00:00.Z','2024-01-01T00:00:00z','２０２４-01-01T00:00:00Z','2024-01-01T00:00:00Z\x00','2024-01-01T00:00:00Z\n','2024-01-01T00:00:00-00:00','2024-01-01T00:00:00+0000','2024-01-01T00:00:00,1Z','2024-1-01T00:00:00Z','2024-01-01T00:00:0Z','x'*4096]
REJECTS=['stored=P("2024-01-01T00:00:00Z")','print(P)','P()','P(1).isoformat()','P(True).isoformat()','P(b"2024").isoformat()','P("2024", None).isoformat()','P("2024",default_timezone=None).isoformat()','P(datestring="2024").isoformat()','P(*["2024"]).isoformat()','P("2024",**{}).isoformat()','P("2024").isoformat(" ")','P("2024").isoformat(timespec="seconds")','P("2024").strftime("%Y")','P("2024").year','P("2024").isoformat','I.is_iso8601("2024")','I.UTC','from iso8601 import *','from iso8601 import UTC','from iso8601.iso8601 import parse_date','import iso8601 as print','from iso8601 import parse_date as __annotations__','P=2','P(open("MUST_NOT_EXIST","w")).isoformat()','P(None).isoformat()','P("2024").isoformat(*[])']
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference.resolve()
 assert hashlib.sha256(ref.read_bytes()).hexdigest()==SHA
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(ref),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-iso8601-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src,err=None,ref_err=None):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_iso8601' in rs.read_bytes()
   ref=run([sys.executable,'-S',path],d,python_env) if err is None or ref_err else None
   if err is None:assert ref.returncode==0,ref.stderr
   elif ref_err:assert ref.returncode!=0 and ref.stderr.splitlines()[-1].endswith(ref_err),ref.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if err is None:
     assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(src[:100],got.stderr,ref.stderr);runs+=1;outbytes+=len(got.stdout)
    else:
     assert got.returncode!=0 and got.stderr.rstrip().endswith(err),got.stderr
     if ref_err:assert got.stdout==ref.stdout,(got.stdout,ref.stdout)
     else:assert not got.stdout,got.stdout
     runtime+=1
  both('''def val(s: str)->str:
    print("evaluated",s)
    return s
x=P(val("2024-02-29T23:59:59Z")).isoformat()
print(x, len(x), str(x))
print(I.parse_date("0001-01-01T00:00:00+00:00").isoformat())
print(iso8601.parse_date("9999-12-31T23:59:59.999999Z").isoformat())
print(P("2024-02-29T12:23:34.1Z").isoformat())
print(P("2024-02-29T12:23:34.000000Z").isoformat())
print(False and bool(P(val("invalid")).isoformat()))
print(True or bool(P(val("invalid")).isoformat()))
if False:
    print(P(val("invalid")).isoformat())
''')
  rng=random.Random(139)
  for batch in range(10):
   lines=[]
   for i in range(66):
    y=rng.choice([1,4,100,400,1900,2000,2024,9999,rng.randint(1,9999)])
    m=rng.randint(1,12);day=rng.randint(1,calendar.monthrange(y,m)[1])
    h=rng.randint(0,23);mi=rng.randint(0,59);ss=rng.randint(0,59)
    n=rng.randrange(7);f='' if n==0 else '.'+str(rng.randrange(10**n)).zfill(n)
    v=f'{y:04}-{m:02}-{day:02}T{h:02}:{mi:02}:{ss:02}{f}'+rng.choice(['Z','+00:00'])
    lines.append(f'print({rng.choice(["P","I.parse_date","iso8601.parse_date"])}({v!r}).isoformat())')
   both('\n'.join(lines)+'\n')
  for s,msg in ERRORS:
   token=f'ParseError: {msg}'.encode()
   both(f'print("before")\nprint(P({s!r}).isoformat())\n',token,token)
  for s in OUTSIDE:
   both(f'print(P({s!r}).isoformat())\n',b'in supported subset')
  for src in REJECTS:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import iso8601\n','import iso8601 as I\n','from iso8601 import parse_date\n','from iso8601 import parse_date as P\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_iso8601' not in got.stdout;unused+=1
 print(f'PASS iso8601: {runs} reference binary runs, {outbytes} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports, 660 random timestamps')
if __name__=='__main__':main()
