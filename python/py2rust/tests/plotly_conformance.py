"""Conformance for independently bounded Plotly Scatter output property projection.
Only synthetic inputs; no renderer, browser, network or installation.
"""
import argparse, hashlib, os, pathlib, random, shutil, stat, subprocess, sys, tempfile, zipfile

PINS=[
 ("plotly-7.3.0-py3-none-any.whl","b8f1723ead232c788fd26f1d49d2635d99f0040fc3b4a2544c4d90c490af6e95"),
 ("narwhals-2.31.0-py3-none-any.whl","0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6"),
 ("packaging-26.2-py3-none-any.whl","5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e"),
]
HEADER='import plotly.graph_objects as G\nimport plotly.graph_objects\nfrom plotly import graph_objects as O\nfrom plotly.graph_objects import Scatter as S\n'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wheel-dir',required=True,type=pathlib.Path);p.add_argument('--converter',default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py',type=pathlib.Path);p.add_argument('--rustc',default='rustc');a=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 wheels=[(a.wheel_dir/name).resolve() for name,_ in PINS]
 for f,(_,sha) in zip(wheels,PINS):assert hashlib.sha256(f.read_bytes()).hexdigest()==sha
 converter=a.converter.resolve();rustc=str(pathlib.Path(shutil.which(a.rustc)).resolve())
 env={"PATH":"","LC_ALL":"C.UTF-8"}
 def run(args,d,e=env):return subprocess.run(list(map(str,args)),cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
 with tempfile.TemporaryDirectory(prefix='aor-plotly-') as tmp:
  d=pathlib.Path(tmp);ref=d/'reference'
  with zipfile.ZipFile(wheels[0]) as z:
   for item in z.infolist():
    path=pathlib.PurePosixPath(item.filename);assert not path.is_absolute() and '..' not in path.parts and stat.S_IFMT(item.external_attr>>16)!=stat.S_IFLNK
   z.extractall(ref)
  refenv=dict(env,PYTHONPATH=os.pathsep.join(map(str,[ref,*wheels[1:]])),PYTHONUTF8='1')
  src=d/'fixture.py';rs=d/'test.rs';total=0;digest=hashlib.sha256();runs=0
  fixture=HEADER+'''from heapq import heappush
a=S(x=[3,4],y=[9]).to_plotly_json()['x']
b=S(y=[9],x=[3,4]).to_plotly_json()['x']
heappush(a,1)
print(a,b)
print(G.Scatter(y=[7], x=[1,2]).to_plotly_json()['y'])
print(O.Scatter(x=[],y=[6]).to_plotly_json()['x'])
print(plotly.graph_objects.Scatter(x=[0],y=[]).to_plotly_json()['type'])
print(S(x=[-170141183460469231731687303715884105728,+170141183460469231731687303715884105727],y=[]).to_plotly_json()['x'])
print(len(S(x=[],y=[2]).to_plotly_json()['y']))
'''
  rng=random.Random(255);keys=('x','y','type');constructors=('S','G.Scatter','O.Scatter','plotly.graph_objects.Scatter')
  for i in range(256):
   vals=[[rng.choice((-(1<<127),(1<<127)-1,0,1,-1,rng.randint(-100000,100000))) for _ in range(rng.randrange(0,16))] for j in range(2)]
   args=list(zip(('x','y'),vals));rng.shuffle(args)
   fixture+='print('+rng.choice(constructors)+'('+','.join(f'{k}={v!r}' for k,v in args)+').to_plotly_json()['+repr(rng.choice(keys))+'])\n'
  fixture+='print(len(S(x='+repr(list(range(4096)))+',y=[]).to_plotly_json()["x"]))\n'
  fixture+='print(S(y='+repr(list(range(4096)))+',x=[]).to_plotly_json()["y"][-1])\n'
  src.write_text(fixture);want=run([sys.executable,'-S',src],d,refenv);assert want.returncode==0 and not want.stderr,want.stderr
  tr=run([sys.executable,converter,src,'-o',rs],d);assert tr.returncode==0,tr.stderr
  assert b'mod py_plotly' in rs.read_bytes()
  for name,flags in (('debug',[]),('opt',['-O'])):
   exe=d/name;b=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,dict(env,PATH=os.environ.get('PATH','')));assert b.returncode==0,b.stderr
   got=run([exe],d);assert (got.returncode,got.stdout,got.stderr)==(want.returncode,want.stdout,want.stderr),(got.stderr,want.stderr)
   total+=len(got.stdout);digest.update(got.stdout);runs+=1
  invalid=[
   'print(S(x=[1]).to_plotly_json()["x"])','print(S(y=[]).to_plotly_json()["type"])','print(S([1],y=[]).to_plotly_json()["x"])',
   'print(S(x=[1],y=[2],name="n").to_plotly_json()["x"])','print(S(x=(1,),y=[]).to_plotly_json()["x"])',
   'print(S(x=[True],y=[]).to_plotly_json()["x"])','print(S(x=[1],y=[1.0]).to_plotly_json()["type"])',
   'print(S(x=[[1]],y=[]).to_plotly_json()["x"])','print(S(x=[1+2],y=[]).to_plotly_json()["x"])',
   'print(S(x=[170141183460469231731687303715884105728],y=[]).to_plotly_json()["x"])',
   'print(S(x=[open("MUST_NOT_EXIST","w")],y=[]).to_plotly_json()["type"])',
   'k="x"\nprint(S(x=[],y=[]).to_plotly_json()[k])','print(S(x=[],y=[]).to_plotly_json()["z"])',
   'd=S(x=[],y=[]).to_plotly_json()','s=S(x=[],y=[])',
   'print(S(x=[],y=[]).to_plotly_json(1)["x"])','print(S(x=[],y=[]).to_dict()["x"])',
   'print(S(x=['+','.join(['1']*4097)+'],y=[]).to_plotly_json()["type"])',
   'from plotly import Scatter','from plotly.graph_objects import Bar','import plotly as P','import plotly.graph_objects as print',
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
   src.write_text(imp+'\nprint(1)\n');got=run([sys.executable,converter,src],d);assert got.returncode==plain.returncode==0 and got.stdout==plain.stdout and b'mod py_plotly' not in got.stdout;unused+=1
 print(f'PASS {runs} actual binaries, {total} stdout bytes SHA{digest.hexdigest()}, 256 random projections, {atomic} atomic rejects, {unused} unused imports')
if __name__=='__main__':main()
