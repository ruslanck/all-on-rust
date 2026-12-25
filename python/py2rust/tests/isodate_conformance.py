"""Pinned isodate complete-date subset conformance; pure wheel, no install."""
import argparse,calendar,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile
SHA="28009937d8031054830160fce6d409ed342816b543597cece116d966c6d99e15"
PREFIX='import isodate\nimport isodate as I\nfrom isodate import parse_date as D\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference.resolve()
 assert hashlib.sha256(ref.read_bytes()).hexdigest()==SHA
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(ref),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-isodate-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src,err=None,ref_err=None):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_isodate' in rs.read_bytes()
   ref=run([sys.executable,'-S',path],d,python_env) if err is None or ref_err else None
   if err is None:assert ref.returncode==0,ref.stderr
   elif ref_err:assert ref.returncode!=0 and ref_err in ref.stderr,ref.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if err is None:
     assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(src[:100],got.stderr,ref.stderr);runs+=1;outbytes+=len(got.stdout)
    else:
     assert got.returncode!=0 and err in got.stderr,got.stderr
     if ref_err:assert got.stdout==ref.stdout,(got.stdout,ref.stdout)
     else:assert not got.stdout,got.stdout
     runtime+=1
  both("""def val(s: str)->str:
    print("evaluated",s)
    return s
x=D(val("2024-02-29")).isoformat()
print(x, len(x), str(x))
print(I.parse_date("0001-01-01").isoformat())
print(isodate.parse_date("9999-12-31").isoformat())
print(D("2024-00-31").isoformat())
print(D("2000-02-29").isoformat())
print(False and bool(D(val("invalid")).isoformat()))
print(True or bool(D(val("invalid")).isoformat()))
if False:
    print(D(val("invalid")).isoformat())
""")
  rng=random.Random(138)
  for batch in range(10):
   lines=[]
   for i in range(65):
    y=rng.choice([1,4,100,400,1900,2000,2024,9999,rng.randint(1,9999)])
    m=rng.randint(0,12);d_=rng.randint(1,calendar.monthrange(y,m or 1)[1])
    v=f'{y:04}-{m:02}-{d_:02}'
    lines.append(f'print({rng.choice(["D","I.parse_date","isodate.parse_date"])}({v!r}).isoformat())')
   both('\n'.join(lines)+'\n')
  for s,token in [
   ('0000-01-01',b'ValueError: year 0 is out of range'),('0000-99-00',b'ValueError: year 0 is out of range'),
   ('2024-13-01',b'ValueError: month must be in 1..12'),('2024-99-00',b'ValueError: month must be in 1..12'),
   ('2024-01-00',b'ValueError: day is out of range for month'),('2024-00-00',b'ValueError: day is out of range for month'),
   ('2023-02-29',b'ValueError: day is out of range for month'),('1900-02-29',b'ValueError: day is out of range for month'),
   ('2024-04-31',b'ValueError: day is out of range for month'),('9999-12-32',b'ValueError: day is out of range for month'),
  ]:
   both(f'print("before")\nprint(D({s!r}).isoformat())\n',token,token)
  for s in ['','2024-01','20240101','2024-001','2024-W01-1','2024','2024-1-01','+2024-01-01','２０２４-01-01','2024-01-01\x00','2024-01-01\n','x'*4096]:
   both(f'print(D({s!r}).isoformat())\n',b'in supported subset')
  for src in ['stored=D("2024-01-01")','print(D)','D()','D(1).isoformat()','D(True).isoformat()','D(b"2024-01-01").isoformat()','D("2024", 4).isoformat()','D("2024", defaultmonth=1).isoformat()','D(*["2024"]).isoformat()','D("2024",**{}).isoformat()','D("2024").isoformat(" ")','D("2024").isoformat(timespec="seconds")','D("2024").strftime("%Y")','D("2024").year','D("2024").isoformat','I.parse_datetime("2024-01-01T00:00:00Z")','from isodate import *','from isodate import date_isoformat','from isodate.isodates import parse_date','import isodate as print','from isodate import parse_date as __annotations__','D=2','D(open("MUST_NOT_EXIST","w")).isoformat()','D(None).isoformat()','D("2024").isoformat(*[])']:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import isodate\n','import isodate as I\n','from isodate import parse_date\n','from isodate import parse_date as D\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_isodate' not in got.stdout;unused+=1
 print(f'PASS isodate: {runs} reference binary runs, {outbytes} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports, 650 random dates')
if __name__=='__main__':main()
