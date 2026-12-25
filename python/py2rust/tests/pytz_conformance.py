"""Conformance of the narrow pytz UTC projection against a pinned pure wheel."""
import argparse,calendar,hashlib,os,pathlib,random,shutil,subprocess,sys,tempfile
SHA='7fed3fee8fd6bd4a2b7b75a8d56021d0624127bf69bd5691f115db929ac570b3'
PREFIX='import pytz as P\nfrom pytz import timezone as T\nfrom datetime import datetime as D\n'
ERRORS=[(0,13,0,24,60,60,1000000),(10000,1,1),(-2147483648,1,1),(2147483647,1,1),(2024,0,1),(2024,13,1),(2024,2,0),(1900,2,29),(2024,4,31),(2024,2,29,24,60,60,1000000),(2024,2,29,-1),(2024,2,29,0,60,60,1000000),(2024,2,29,0,-1),(2024,2,29,0,0,60,1000000),(2024,2,29,0,0,-1),(2024,2,29,0,0,0,1000000),(2024,2,29,0,0,0,-1)]
REJECTS=['stored=T("UTC")','stored=T("UTC").localize(D(2024,1,1))','T("GMT").localize(D(2024,1,1)).isoformat()','T("utc").localize(D(2024,1,1)).isoformat()','T(zone="UTC").localize(D(2024,1,1)).isoformat()','T("UTC",None).localize(D(2024,1,1)).isoformat()','T(*["UTC"]).localize(D(2024,1,1)).isoformat()','T("UTC").localize(D(2024,1,1),is_dst=False).isoformat()','T("UTC").localize(dt=D(2024,1,1)).isoformat()','T("UTC").localize(D(2024,1)).isoformat()','T("UTC").localize(D(2024,1,1,0,0,0,0,None)).isoformat()','T("UTC").localize(D(2024,1,1,tzinfo=None)).isoformat()','T("UTC").localize(D(2024,1,1,fold=0)).isoformat()','T("UTC").localize(D(2024,1,1,True)).isoformat()','T("UTC").localize(D(2024,1,1,1.0)).isoformat()','T("UTC").localize(D(2024,1,1,1+1)).isoformat()','T("UTC").localize(D(2147483648,1,1)).isoformat()','T("UTC").localize(D(*[2024,1,1])).isoformat()','T("UTC").localize(D(2024,1,1,**{})).isoformat()','T("UTC").localize("2024").isoformat()','T("UTC").localize(D(2024,1,1)).isoformat(" ")','T("UTC").localize(D(2024,1,1)).isoformat(timespec="seconds")','T("UTC").localize(D(2024,1,1)).strftime("%Y")','T("UTC").localize(D(2024,1,1)).isoformat','P.UTC','from pytz import *','from pytz import UTC','import pytz as print','from pytz import timezone as __annotations__','T=2','T("UTC").localize(open("MUST_NOT_EXIST","w")).isoformat()']
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',default='rustc');o=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux';ref=o.reference.resolve();assert hashlib.sha256(ref.read_bytes()).hexdigest()==SHA
 converter=o.converter.resolve();rustc=pathlib.Path(shutil.which(o.rustc)).resolve()
 native={'PATH':'','LC_ALL':'C.UTF-8'};python_env={**native,'PYTHONPATH':str(ref),'PYTHONUTF8':'1'}
 def run(cmd,d,env=native):return subprocess.run(list(map(str,cmd)),cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
 runs=outbytes=atomic=runtime=unused=0
 with tempfile.TemporaryDirectory(prefix='aor-pytz-') as td:
  d=pathlib.Path(td);path=d/'test.py';rs=d/'test.rs'
  def both(src,invalid=False):
   nonlocal runs,outbytes,runtime
   path.write_text(PREFIX+src,encoding='utf-8');t=run([sys.executable,converter,path,'-o',rs],d);assert t.returncode==0,(src[:300],t.stderr)
   assert b'mod py_pytz' in rs.read_bytes()
   ref=run([sys.executable,'-S',path],d,python_env);assert (ref.returncode!=0)==invalid,ref.stderr
   for mode,flags in [('debug',[]),('optimized',['-O'])]:
    exe=d/mode;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert b.returncode==0,b.stderr
    got=run([exe],d)
    if not invalid:
     assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(src[:100],got.stderr,ref.stderr);runs+=1;outbytes+=len(got.stdout)
    else:
     assert got.returncode!=0 and got.stderr.rstrip().endswith(ref.stderr.splitlines()[-1]) and got.stdout==ref.stdout,(got.stderr,ref.stderr,got.stdout,ref.stdout);runtime+=1
  both('''print(P.timezone('UTC').localize(D(2024,2,29,1,2,3,4)).isoformat())
print(T('UTC').localize(D(1,1,1)).isoformat())
print(T('UTC').localize(D(9999,12,31,23,59,59,999999)).isoformat())
x=T('UTC').localize(D(2020,1,2,3,4,5)).isoformat()
print(x,len(x),str(x))
print(False and bool(T('UTC').localize(D(0,0,0)).isoformat()))
print(True or bool(T('UTC').localize(D(0,0,0)).isoformat()))
''')
  rng=random.Random(140)
  for batch in range(10):
   lines=[]
   for _ in range(66):
    y=rng.choice([1,4,100,400,1900,2000,2024,9999,rng.randint(1,9999)]);m=rng.randint(1,12);day=rng.randint(1,calendar.monthrange(y,m)[1]);h=rng.randrange(24);mi=rng.randrange(60);s=rng.randrange(60);us=rng.randrange(1000000);n=rng.randint(3,7)
    v=(y,m,day,h,mi,s,us)[:n];lines.append(f'print({rng.choice(["T","P.timezone"])}("UTC").localize(D{v!r}).isoformat())')
   both('\n'.join(lines)+'\n')
  for values in ERRORS:both(f'print("before")\nprint(T("UTC").localize(D{values!r}).isoformat())\n',True)
  for src in REJECTS:
   path.write_text(PREFIX+src+'\n');rs.write_bytes(b'old')
   for flags in ([],['-o',rs]):
    tr=run([sys.executable,converter,path,*flags],d);assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(src,tr.stderr);atomic+=1
  path.write_text('print(1)\n');plain=run([sys.executable,converter,path],d)
  for imp in ('import pytz\n','import pytz as P\n','from pytz import timezone\n','from pytz import timezone as T\n'):
   path.write_text(imp+'print(1)\n');got=run([sys.executable,converter,path],d);assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_pytz' not in got.stdout;unused+=1
 print(f'PASS pytz: {runs} reference binary runs, {outbytes} matching stdout bytes, {atomic} atomic rejects, {runtime} runtime errors, {unused} unused imports, 660 random timestamps')
if __name__=='__main__':main()
