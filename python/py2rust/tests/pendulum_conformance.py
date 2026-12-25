"""Pinned Pendulum date/day-addition conformance; pure wheels, no installation."""
import argparse,calendar,datetime,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile
WHEELS={
 "pendulum-3.3.0-py3-none-any.whl":"3a89816a1aaa6f068fe17f30ddd6c5d9a4a8dad62f8612da28c29a8810773fd4",
 "python_dateutil-2.9.0.post0-py2.py3-none-any.whl":"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
 "six-1.17.0-py2.py3-none-any.whl":"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
 "tzdata-2026.2-py2.py3-none-any.whl":"bbe9af844f658da81a5f95019480da3a89415801f6cc966806612cc7169bffe7",
}
PREFIX='import pendulum\nimport pendulum as P\nfrom pendulum import date as D\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference-dir',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference_dir.resolve()
 for n,h in WHEELS.items(): assert hashlib.sha256((ref/n).read_bytes()).hexdigest()==h,n
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':os.pathsep.join(str(ref/n) for n in WHEELS),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-pendulum-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src,err=None):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_pendulum' in rs.read_bytes()
   ref=run([sys.executable,'-S',path],d,python_env)
   if err is None:assert ref.returncode==0,ref.stderr
   else:assert ref.returncode!=0 and ref.stderr.splitlines()[-1]==err,ref.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if err is None:
     assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(src[:100],got.stderr,ref.stderr);runs+=1;outbytes+=len(got.stdout)
    else:
     assert got.returncode!=0 and err in got.stderr,got.stderr
     assert got.stdout==ref.stdout,(got.stdout,ref.stdout);runtime+=1
  both("""def val(n: int)->int:
    print("evaluated", n)
    return n
x=D(val(2024),val(2),val(28)).add(days=val(2)).isoformat()
print(x,len(x),str(x))
print(P.date(1,1,1).add(days=3652058).isoformat())
print(pendulum.date(9999,12,31).add(days=-3652058).isoformat())
print(D(1900,3,1).add(days=-1).isoformat())
print(D(2000,3,1).add(days=-1).isoformat())
print(D(2024,12,31).add(days=1).isoformat())
print(D(2024,2,29).add(days=0).isoformat())
print(False and bool(D(val(0),1,1).add(days=1).isoformat()))
print(True or bool(D(val(0),1,1).add(days=1).isoformat()))
if False:
    print(D(val(0),1,1).add(days=1).isoformat())
""")
  rng=random.Random(137)
  for batch in range(10):
   lines=[]
   for i in range(70):
    y=rng.choice([1,4,100,400,1900,2000,2024,9999,rng.randint(1,9999)])
    m=rng.randint(1,12);day=rng.randint(1,calendar.monthrange(y,m)[1])
    o=datetime.date(y,m,day).toordinal()
    n=rng.choice([1-o,3652059-o,0,rng.randint(1-o,3652059-o),rng.randint(max(1-o,-1000),min(3652059-o,1000))])
    lines.append(f'print({rng.choice(["D","P.date","pendulum.date"])}({y},{m},{day}).add(days={n}).isoformat())')
   both('\n'.join(lines)+'\n')
  for args,err in [
   ((0,1,1,1),b'ValueError: year 0 is out of range'),((10000,1,1,1),b'ValueError: year 10000 is out of range'),
   ((-1,13,0,1),b'ValueError: year -1 is out of range'),((2024,13,1,1),b'ValueError: month must be in 1..12'),
   ((2024,0,1,0),b'ValueError: month must be in 1..12'),((1900,2,29,1),b'ValueError: day is out of range for month'),
   ((2024,1,-1,1),b'ValueError: day is out of range for month'),((1,1,1,-1),b'OverflowError: date value out of range'),
   ((9999,12,31,1),b'OverflowError: date value out of range'),((1,1,1,999999999),b'OverflowError: date value out of range'),
   ((1,1,1,-999999999),b'OverflowError: date value out of range'),((1,1,1,1000000000),b'OverflowError: days=1000000000; must have magnitude <= 999999999'),
   ((1,1,1,-1000000000),b'OverflowError: days=-1000000000; must have magnitude <= 999999999'),
   ((1,1,1,2147483648),b'OverflowError: Python int too large to convert to C int'),
   ((1,1,1,-2**127),b'OverflowError: Python int too large to convert to C int'),
   ((2**32,1,1,0),b'OverflowError: signed integer is greater than maximum'),
   ((1,-2**32,1,0),b'OverflowError: signed integer is less than minimum'),
   ((0,0,2**64,0),b'OverflowError: Python int too large to convert to C long'),
   ((1,1,-2**127,0),b'OverflowError: Python int too large to convert to C long'),
  ]:
   y,m,day,n=args;both(f'print("before")\nprint(D({y},{m},{day}).add(days={n}).isoformat())\n',err)
  both("""def val(n: int)->int:
    print("evaluated",n)
    return n
print(D(val(0),val(1),val(1)).add(days=val(2)).isoformat())
""",b'ValueError: year 0 is out of range')
  for src in ['stored=D(2024,1,1)','stored=D(2024,1,1).add(days=1)','print(D)','D()','D(True,1,1).add(days=0).isoformat()','D(2024,True,1).add(days=0).isoformat()','D(2024,1,True).add(days=0).isoformat()','D(2024,1,1).add(days=True).isoformat()','D(2024.0,1,1).add(days=0).isoformat()','D(2024,1,1).add(days=1.5).isoformat()','D(year=2024,month=1,day=1).add(days=1).isoformat()','D(2024,1,1).add(1).isoformat()','D(2024,1,1).add().isoformat()','D(2024,1,1).add(days=1,months=1).isoformat()','D(2024,1,1).add(months=1).isoformat()','D(2024,1,1).subtract(days=1).isoformat()','D(2024,1,1).isoformat()','D(2024,1,1).add(days=1).to_date_string()','D(2024,1,1).add(days=1).isoformat("x")','D(2024,1,1).add(days=1).isoformat(timespec="x")','D(2024,1,1).add(days=1).year','D(2024,1,1).add(days=1).isoformat','D(*[2024,1,1]).add(days=1).isoformat()','D(2024,1,1).add(**{}).isoformat()','D(2024,1,1).add(days=1).isoformat(*[])','P.now()','from pendulum import *','from pendulum import Date','from pendulum.date import Date','import pendulum as print','D=2','D(open("MUST_NOT_EXIST","w"),1,1).add(days=1).isoformat()']:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import pendulum\n','import pendulum as P\n','from pendulum import date\n','from pendulum import date as D\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_pendulum' not in got.stdout;unused+=1
 print(f'PASS pendulum: {runs} reference binary runs, {outbytes} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports, 700 random dates')
if __name__=='__main__':main()
