"""Pinned Arrow UTC subset conformance; reference uses pure wheels without installation."""
import argparse,calendar,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile
WHEELS={
 "arrow-1.4.0-py3-none-any.whl":"749f0769958ebdc79c173ff0b0670d59051a535fa26e8eba02953dc19eb43205",
 "python_dateutil-2.9.0.post0-py2.py3-none-any.whl":"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
 "six-1.17.0-py2.py3-none-any.whl":"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
 "tzdata-2026.2-py2.py3-none-any.whl":"bbe9af844f658da81a5f95019480da3a89415801f6cc966806612cc7169bffe7",
}
PREFIX='import arrow\nimport arrow as A\nfrom arrow import get as G\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference-dir',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference_dir.resolve()
 for n,h in WHEELS.items(): assert hashlib.sha256((ref/n).read_bytes()).hexdigest()==h,n
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':os.pathsep.join(str(ref/n) for n in WHEELS),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-arrow-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src,err=None,ref_err=None):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8')
   t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_arrow' in rs.read_bytes()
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
x=G(val("2024-02-29T24:00:00Z")).isoformat()
print(x, len(x), str(x))
print(A.get("0001-01-01T00:00:00+00:00").isoformat())
print(arrow.get("9999-12-31T23:59:59.999999Z").isoformat())
print(G("2024-02-29T12:23:34.1Z").isoformat())
print(G("2024-02-29T12:23:34.000000Z").isoformat())
print(False and bool(G(val("invalid")).isoformat()))
print(True or bool(G(val("invalid")).isoformat()))
if False:
    print(G(val("invalid")).isoformat())
""")
  rng=random.Random(136)
  for batch in range(10):
   lines=[]
   for i in range(66):
    y=rng.choice([1,4,100,400,1900,2000,2024,9999,rng.randint(1,9999)])
    m=rng.randint(1,12);d_=rng.randint(1,calendar.monthrange(y,m)[1])
    h=rng.randint(0,23);mi=rng.randint(0,59);ss=rng.randint(0,59)
    if i%7==0 and (y,m,d_)!=(9999,12,31): h,mi,ss=24,0,0
    n=rng.randrange(7);f='' if n==0 else '.'+str(rng.randrange(10**n) if h!=24 else 0).zfill(n)
    v=f'{y:04}-{m:02}-{d_:02}T{h:02}:{mi:02}:{ss:02}{f}'+rng.choice(['Z','+00:00'])
    lines.append(f'print({rng.choice(["G","A.get","arrow.get"])}({v!r}).isoformat())')
   both('\n'.join(lines)+'\n')
  for s,token in [
   ('0000-01-01T00:00:00Z',b'ValueError: year 0 is out of range'),('2024-13-01T00:00:00Z',b'ValueError: month must be in 1..12'),
   ('2023-02-29T00:00:00Z',b'ValueError: day is out of range for month'),('1900-02-29T00:00:00Z',b'ValueError: day is out of range for month'),
   ('2024-01-01T25:00:00Z',b'ValueError: hour must be in 0..23'),('2024-01-01T00:60:00Z',b'ValueError: minute must be in 0..59'),
   ('2024-01-01T00:00:60Z',b'ValueError: second must be in 0..59'),('2024-01-01T24:01:00Z',b'ParserError: Midnight at the end of day must not contain minutes'),
   ('2024-01-01T24:00:01Z',b'ParserError: Midnight at the end of day must not contain seconds'),('2024-01-01T24:00:00.1Z',b'ParserError: Midnight at the end of day must not contain microseconds'),
   ('9999-12-31T24:00:00Z',b'OverflowError: date value out of range'),('0000-01-01T24:01:00Z',b'ParserError: Midnight at the end of day must not contain minutes'),
  ]:
   both(f'print("before")\nprint(G({s!r}).isoformat())\n',token,token)
  for s in ['','2024-01-01','2024-01-01T00:00:00','2024-01-01T00:00:00+01:00','2024-01-01 00:00:00Z','2024-01-01T00:00:00.1234567Z','2024-01-01T00:00:00.Z','2024-01-01T00:00:00z','２０２４-01-01T00:00:00Z','2024-01-01T00:00:00Z\x00','x'*4096]:
   both(f'print(G({s!r}).isoformat())\n',b'in supported subset')
  for src in ['stored=G("2024-01-01T00:00:00Z")','print(G)','G()','G(1).isoformat()','G(True).isoformat()','G(b"2024").isoformat()','G("2024", "YYYY").isoformat()','G("2024",tzinfo="UTC").isoformat()','G(*["2024"]).isoformat()','G("2024",**{}).isoformat()','G("2024").isoformat(" ")','G("2024").isoformat(timespec="seconds")','G("2024").format()','G("2024").datetime','G("2024").isoformat','A.now()','A.utcnow()','from arrow import *','from arrow import Arrow','from arrow.api import get','import arrow as print','from arrow import get as __annotations__','G=2','G(open("MUST_NOT_EXIST","w")).isoformat()','G(None).isoformat()','G("2024").isoformat(*[])']:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import arrow\n','import arrow as A\n','from arrow import get\n','from arrow import get as G\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_arrow' not in got.stdout;unused+=1
 print(f'PASS arrow: {runs} reference binary runs, {outbytes} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports, 660 random timestamps')
if __name__=='__main__':main()
