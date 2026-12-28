"""Pinned native plotnine aes read-only mapping conformance."""
import argparse,hashlib,importlib.metadata,json,os,pathlib as P,random,stat,subprocess as sp,sys,tempfile,zipfile
PINS={'plotnine-0.15.9-py3-none-any.whl': ['36f4526235b3ddd9ea379dd677093ea2ee1b58ab98adec1bde891930283448cd', 404], 'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl': ['704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507', 924], 'pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl': ['fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045', 1558], 'matplotlib-3.10.8-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl': ['3ab4aabc72de4ff77b3ec33a6d78a68227bf1123465887f9905ba79184a1cc04', 594], 'statsmodels-0.15.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl': ['c6f2bd48915cc9b3b95c3c7f6ac363b6f8aaa38172962ba5f7f6885f0dfe57f2', 1569], 'scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl': ['f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218', 1432], 'mizani-0.14.6-py3-none-any.whl': ['a3d3ec364018efaa0e259d530303576156bac7741faa66167c9b50aaf19c3d73', 51], 'patsy-1.0.2-py2.py3-none-any.whl': ['37bfddbc58fcf0362febb5f54f10743f8b21dd2aa73dec7e7ef59d1b02ae668a', 35], 'contourpy-1.3.3-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl': ['4d00e655fcef08aba35ec9610536bfe90267d7ab5ba944f7032549c55a146da1', 24], 'cycler-0.12.1-py3-none-any.whl': ['85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30', 7], 'fonttools-4.61.1-cp312-cp312-manylinux1_x86_64.manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_5_x86_64.whl': ['10d88e55330e092940584774ee5e8a6971b01fc2f4d3466a1d6c158230880796', 353], 'kiwisolver-1.4.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl': ['f6008a4919fdbc0b0097089f67a1eb55d950ed7e90ce2cc3e640abadd2757a04', 10], 'packaging-26.2-py3-none-any.whl': ['5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e', 27], 'pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl': ['42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca', 139], 'pyparsing-3.3.4-py3-none-any.whl': ['908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac', 23], 'python_dateutil-2.9.0.post0-py2.py3-none-any.whl': ['a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427', 25], 'six-1.17.0-py2.py3-none-any.whl': ['4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274', 6]}
H='from plotnine import aes\nfrom plotnine import aes as A\nimport plotnine\nimport plotnine as P\n'
B='m=aes(x="time",y="value")\na=m\nprint(m,len(m),bool(m),str(m))\nprint(m["x"],m["y"],A(y="b",x="a")["x"],plotnine.aes(x="x",y="y")["y"])\nm=P.aes(x="new",y="data")\nprint(a,m)\n'
R=[('print(aes())', 1), ('print(aes(x="a"))', 1), ('print(aes(y="b"))', 1), ('print(aes("a","b"))', 1), ('print(aes("a",y="b"))', 1), ('print(aes(x="a",y="b",color="c"))', 1), ('print(aes(x="a",x="a",y="b"))', 1), ('print(aes(x=None,y="b"))', 1), ('print(aes(x=1,y="b"))', 1), ('print(aes(x=True,y="b"))', 1), ('print(aes(x="",y="b"))', 1), ('print(aes(x="1a",y="b"))', 1), ('print(aes(x="a b",y="b"))', 1), ('print(aes(x="a.1",y="b"))', 1), ('print(aes(x="а",y="b"))', 1), ('print(aes(x="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",y="b"))', 1), ('x="a"\nprint(aes(x=x,y="b"))', 2), ('print(aes(x=open("MUST_NOT_EXIST","w"),y="b"))', 1), ('print(aes(x="a",y="b")["color"])', 1), ('print(aes(x="a",y="b")[0])', 1), ('print(aes(x="a",y="b")[True])', 1), ('print(aes(x="a",y="b")["x":"y"])', 1), ('x="x"\nprint(aes(x="a",y="b")[x])', 2), ('print(aes(x="a",y="b").keys())', 1), ('print(aes(x="a",y="b").items())', 1), ('print(aes(x="a",y="b").get("x"))', 1), ('m=aes(x="a",y="b")\nm["x"]="c"', 2), ('m=aes(x="a",y="b")\nm.update({"x":"b"})', 2), ('m=aes(x="a",y="b")\nprint(m is m)', 2), ('print(aes(x="a",y="b")==aes(x="a",y="b"))', 1), ('for k in aes(x="a",y="b"):\n    print(k)', 1), ('print(list(aes(x="a",y="b")))', 1), ('print(plotnine.ggplot())', 1), ('from plotnine import ggplot', 1), ('import plotnine.mapping', 1), ('from plotnine import aes as print', 1), ('from plotnine import aes as __annotations__', 1), ('aes=1', 1), ('__builtins__=aes(x="a",y="b")', 1), ('__annotations__=aes(x="a",y="b")', 1), ('def f()->str:\n    return str(aes(x="a",y="b"))\nprint(f())', 2)]

def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,cwd,env=None):return sp.run(list(map(str,cmd)),cwd=cwd,env=env,stdout=sp.PIPE,stderr=sp.PIPE,timeout=180)
def main():
 p=argparse.ArgumentParser();p.add_argument('--reference',type=P.Path,required=True);p.add_argument('--converter',type=P.Path,default=P.Path(__file__).resolve().parents[1]/'py2rust.py');p.add_argument('--rustc',type=P.Path,required=True);a=p.parse_args();a.converter=a.converter.resolve();a.rustc=a.rustc.resolve();a.reference=a.reference.resolve()
 stats={'arrays':0,'binaries':0,'bytes':0,'atomic':0,'unused':0};digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix='aor-plotnine-target-') as td:
  d=P.Path(td);ref=d/'reference';ref.mkdir()
  for name,(pin,count) in PINS.items():
   wheel=a.reference/name;assert sha(wheel.read_bytes())==pin
   with zipfile.ZipFile(wheel) as z:
    seen=set();n=0
    for m in z.infolist():
     q=P.PurePosixPath(m.filename)
     assert not q.is_absolute() and '..' not in q.parts and '\\' not in m.filename and not stat.S_ISLNK(m.external_attr>>16)
     if m.is_dir():continue
     assert m.filename not in seen;seen.add(m.filename);n+=1;out=ref/q;out.parent.mkdir(parents=True,exist_ok=True);data=z.read(m);assert not out.exists() or out.read_bytes()==data;out.write_bytes(data)
    assert n==count
  reference=dict(os.environ,PYTHONPATH=str(ref),PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',MPLBACKEND='Agg',MPLCONFIGDIR=str(d/'mplconfig'),LC_ALL='C.UTF-8',TZ='UTC')
  native={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  v=run([sys.executable,'-S','-B','-c','import plotnine; print(plotnine.__version__)'],d,reference);assert (v.returncode,v.stdout,v.stderr)==(0,b'0.15.9\n',b''),v
  src=d/'t.py';rs=d/'t.rs';binary=d/('t.exe' if os.name=='nt' else 't')
  def both(body):
   src.write_text(H+body+'\n');r=run([sys.executable,a.converter,src,'-o',rs],d);assert r.returncode==0,r.stderr;assert b'mod py_plotnine' in rs.read_bytes()
   expected=run([sys.executable,'-S','-B',src],d,reference);assert expected.returncode==0 and not expected.stderr,expected
   for flags in ([],['-O']):
    p=run([a.rustc,'--edition=2021',*flags,rs,'-o',binary],d);assert p.returncode==0,p.stderr
    got=run([binary],d,native);assert (got.returncode,got.stdout,got.stderr)==(0,expected.stdout,b''),(got,expected)
    stats['binaries']+=1;stats['bytes']+=len(got.stdout);digest.update(got.stdout)
  both(B)
  rng=random.Random(263);first='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_';rest=first+'0123456789';pairs=[('_','A'),('a'*64,'Z'+'0'*63),('True','class'),('x','x'),('time','value')]
  def ident(n):return rng.choice(first)+''.join(rng.choice(rest) for _ in range(n-1))
  pairs += [(ident(rng.randrange(1,65)),ident(rng.randrange(1,65))) for _ in range(75)]
  for at in range(0,len(pairs),16):
   lines=[]
   for idx,(x,y) in enumerate(pairs[at:at+16]):
    name=['aes','A','plotnine.aes','P.aes'][idx%4];args=f'x={x!r},y={y!r}' if idx%2==0 else f'y={y!r},x={x!r}';call=f'{name}({args})';lines += ['m='+call,'a=m','print(m, str(a), len(a), bool(m))','print(a["x"],m["y"])',f'print({call}["x"],len({call}),bool({call}))'];stats['arrays']+=1
   both('\n'.join(lines))
  for source,line in R:
   src.write_text(H+source+'\n')
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    c=run([sys.executable,a.converter,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert c.returncode!=0 and c.stderr and not c.stdout,(source,c)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),source
    assert f't.py:{line+4}:'.encode() in c.stderr,(source,line,c.stderr)
    assert not (d/'MUST_NOT_EXIST').exists();stats['atomic']+=1
  src.write_text('print(1)\n');a0=run([sys.executable,a.converter,src],d);src.write_text(H+'print(1)\n');b0=run([sys.executable,a.converter,src],d);assert a0.returncode==b0.returncode==0 and a0.stdout==b0.stdout and b'mod py_plotnine' not in b0.stdout;stats['unused']+=1
 print(json.dumps(stats),digest.hexdigest(),'actual pinned CPython and native debug/optimized exact mapping outputs')
if __name__=='__main__':main()
