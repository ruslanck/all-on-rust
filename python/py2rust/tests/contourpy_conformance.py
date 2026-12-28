"""Finite symmetric midpoint contour conformance, pinned official reference wheels."""
import argparse,hashlib,os,pathlib,shutil,stat,subprocess,sys,tempfile,zipfile
PINS=[
 ('contourpy-1.3.3-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl','4d00e655fcef08aba35ec9610536bfe90267d7ab5ba944f7032549c55a146da1'),
 ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl','704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'),
]
HEADER='import contourpy as C\nimport contourpy\nfrom contourpy import contour_generator as G\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wheel-dir',required=True,type=pathlib.Path);p.add_argument('--converter',default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py',type=pathlib.Path);p.add_argument('--rustc',default='rustc');a=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 converter=a.converter.resolve();rustc=str(pathlib.Path(shutil.which(a.rustc)).resolve())
 env={"PATH":"","LC_ALL":"C.UTF-8"}
 def run(args,d,e=env):return subprocess.run(list(map(str,args)),cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
 with tempfile.TemporaryDirectory(prefix='aor-contourpy-') as tmp:
  d=pathlib.Path(tmp);ref=d/'reference'
  for name,sha in PINS:
   w=a.wheel_dir/name;assert hashlib.sha256(w.read_bytes()).hexdigest()==sha
   with zipfile.ZipFile(w) as z:
    for item in z.infolist():
     path=pathlib.PurePosixPath(item.filename);assert not path.is_absolute() and '..' not in path.parts and stat.S_IFMT(item.external_attr>>16)!=stat.S_IFLNK
    z.extractall(ref)
  refenv=dict(env,PYTHONPATH=str(ref),PYTHONUTF8='1')
  q=run([sys.executable,'-S','-c',"import contourpy,numpy;assert contourpy.__version__=='1.3.3' and numpy.__version__=='2.5.5'"],d,refenv);assert q.returncode==0,q.stderr
  src=d/'fixture.py';rs=d/'test.rs';total=0;digest=hashlib.sha256();runs=0
  fixture=HEADER+'''old=G(z=[[0,1],[0,1]]).lines(0.5)
alias=old
old=C.contour_generator(z=[[3,3],[3,3]]).lines(2.5)
print(len(old),len(alias),len(alias[-1]))
print(float(alias[0][0,0]),float(alias[-1][-2,-1]),float(alias[0][1,0]),float(alias[0][-1,-1]))
'''
  masks=[i for i in range(16) if i not in (6,9)]
  ctors=('G','C.contour_generator','contourpy.contour_generator')
  for lo,hi in [(-1,1),(0,1),(0,2),(-2,-1),(-1000000,1000000),(999999,1000000),(-1000000,-999999),(7,18),(-17,11)]:
   level=(lo+hi)/2
   for m in masks:
    flat=[hi if m&(1<<i) else lo for i in range(4)]
    z=[flat[:2],flat[2:]]
    fixture+=f'x={ctors[m%3]}(z={z!r}).lines({level!r})\nprint(len(x))\n'
    if m not in (0,15):
     fixture+='y=x\nprint(len(y[-1]))\nprint(float(y[0][0,0]),float(y[-1][-2,-1]),float(y[0][-1,0]),float(y[-1][1,-1]))\n'
  src.write_text(fixture)
  want=run([sys.executable,'-S',src],d,refenv);assert want.returncode==0 and not want.stderr,want.stderr
  tr=run([sys.executable,converter,src,'-o',rs],d);assert tr.returncode==0,tr.stderr
  assert b'mod py_contourpy' in rs.read_bytes()
  for name,flags in (('debug',[]),('opt',['-O'])):
   exe=d/name;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,dict(env,PATH=os.environ.get('PATH','')));assert b.returncode==0,b.stderr
   got=run([exe],d);assert (got.returncode,got.stdout,got.stderr)==(want.returncode,want.stdout,want.stderr),(got.stderr,want.stderr)
   total+=len(got.stdout);digest.update(got.stdout);runs+=1
  expr='G(z=[[0,1],[0,1]]).lines(0.5)'
  errors=[
   ('print(len('+expr+'[1]))',b'IndexError: list index out of range'),
   ('print(float('+expr+'[0][2,0]))',b'IndexError: index 2 is out of bounds for axis 0 with size 2'),
   ('print(float('+expr+'[0][0,-3]))',b'IndexError: index -3 is out of bounds for axis 1 with size 2'),
   ('print(len(G(z=[[1,1],[1,1]]).lines(0)[0]))',b'IndexError: list index out of range'),
  ]
  for case,token in errors:
   src.write_text(HEADER+case+'\n');refout=run([sys.executable,'-S',src],d,refenv)
   assert refout.returncode and not refout.stdout and refout.stderr.splitlines()[-1]==token,refout.stderr
   tr=run([sys.executable,converter,src,'-o',rs],d);assert tr.returncode==0,tr.stderr
   exe=d/'err';b=run([rustc,'--edition=2021',rs,'-o',exe],d,dict(env,PATH=os.environ.get('PATH','')));assert b.returncode==0,b.stderr
   got=run([exe],d);assert got.returncode and not got.stdout and token in got.stderr,got.stderr
  invalid=[
   'print(len(G(z=[[0,1],[1,0]]).lines(0.5)))','print(len(G(z=[[0,1],[0,2]]).lines(0.5)))',
   'print(len(G(z=[[0,1],[0,1]]).lines(0)))','print(len(G(z=[[0,1],[0,1]]).lines(0.25)))',
   'print(len(G(z=[[0.,1.],[0,1]]).lines(0.5)))','print(len(G(z=[[False,1],[0,1]]).lines(0.5)))',
   'print(len(G(z=[[0,1]]).lines(0.5)))','print(len(G(z=((0,1),(0,1))).lines(0.5)))',
   'print(len(G(z=[[open("MUST_NOT_EXIST","w"),1],[0,1]]).lines(0.5)))',
   'print(len(G(z=[[0,1],[0,1]],name="serial").lines(0.5)))',
   'print(len(G(z=[[0,1],[0,1]]).lines(level=0.5)))',
   'a='+expr+'\nprint(a)','a='+expr+'\nprint(a[0])','a='+expr+'\nprint(bool(a))',
   'a='+expr+'\nprint(a is a)','a='+expr+'\na[0][0,0]=1','a='+expr+'\nprint(float(a[0][True,0]))',
   'a='+expr+'\nprint(float(a[0][0]))','a='+expr+'\nprint(len(a[0][0]))',
   'from contourpy import LineType','import contourpy as float','from contourpy import *',
  ]
  atomic=0
  for s in invalid:
   src.write_text(HEADER+s+'\n')
   for mode in ('stdout','new','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old')
    tr=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert tr.returncode!=0 and not tr.stdout and b'error:' in tr.stderr and b'Traceback' not in tr.stderr,(s[:100],tr.stderr)
    if mode=='existing':assert rs.read_bytes()==b'old'
    else:assert not rs.exists()
    assert not (d/'MUST_NOT_EXIST').exists();atomic+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src],d)
  unused=0
  for imp in HEADER.splitlines():
   src.write_text(imp+'\nprint(1)\n');got=run([sys.executable,converter,src],d);assert got.returncode==plain.returncode==0 and got.stdout==plain.stdout and b'mod py_contourpy' not in got.stdout;unused+=1
 print(f'PASS {runs} actual binaries, {total} stdout bytes SHA{digest.hexdigest()}, all 14 nonambiguous sign patterns across 9 midpoint levels (126 cases), 4 exact reference bounds, {atomic} atomic rejects, {unused} unused imports')
if __name__=='__main__':main()
