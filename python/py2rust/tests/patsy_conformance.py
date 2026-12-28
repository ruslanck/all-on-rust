"""Pinned native Patsy design matrix conformance, synthetic bounded reference only."""
import argparse,hashlib,json,math,os,pathlib as P,random,stat,struct,subprocess as sp,sys,tempfile,zipfile
PINS={'patsy-1.0.3-py2.py3-none-any.whl':('d3dbebe8fd5f46e29912d030b63c6268647b59bf788a99e2af28a30234cf357c',35),'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl':('704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507',924),'packaging-26.2-py3-none-any.whl':('5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e',27)}
HEAD='from patsy import dmatrix\n'
B=[('print(float(dmatrix("1 + x",{"x":[]})[0,2]))','IndexError: index 0 is out of bounds for axis 0 with size 0'),('print(float(dmatrix("1 + x",{"x":[1,2]})[2,2]))','IndexError: index 2 is out of bounds for axis 0 with size 2'),('print(float(dmatrix("1 + x",{"x":[1,2]})[-3,0]))','IndexError: index -3 is out of bounds for axis 0 with size 2'),('print(float(dmatrix("1 + x",{"x":[1,2]})[0,-3]))','IndexError: index -3 is out of bounds for axis 1 with size 2'),('print(float(dmatrix("1 + x",{"x":[1,2]})[-1,2]))','IndexError: index 2 is out of bounds for axis 1 with size 2'),('print(float(dmatrix("1 + x",{"x":[1]})[-9223372036854775808,0]))','IndexError: index -9223372036854775808 is out of bounds for axis 0 with size 1'),('print(float(dmatrix("1 + x",{"x":[1]})[0,9223372036854775807]))','IndexError: index 9223372036854775807 is out of bounds for axis 1 with size 2'),('print(dmatrix("1 + x",{"x":[]}).shape[2])','IndexError: tuple index out of range'),('print(dmatrix("1 + x",{"x":[1]}).shape[-3])','IndexError: tuple index out of range'),('print(dmatrix("1 + x",{"x":[1]}).shape[-9223372036854775808])','IndexError: tuple index out of range')]
R=[('print(len(dmatrix("1 + x")))',1),('print(len(dmatrix("x",{"x":[1]})))',1),('print(len(dmatrix("1+x",{"x":[1]})))',1),('print(len(dmatrix("1 +",{"x":[1]})))',1),('f="1 + x"\nprint(len(dmatrix(f,{"x":[1]})))',2),('print(len(dmatrix(open("MUST_NOT_EXIST","w"),{"x":[1]})))',1),('print(len(dmatrix("1 + x",{})))',1),('print(len(dmatrix("1 + x",{"x":[1],"y":[2]})))',1),('print(len(dmatrix("1 + x",{"x":[1],"x":[2]})))',1),('print(len(dmatrix("1 + x",{**{"x":[1]}})))',1),('print(len(dmatrix("1 + x",{"y":[1]})))',1),('print(len(dmatrix("1 + x",{"x":(1,)})))',1),('print(len(dmatrix("1 + x",{"x":[[1]]})))',1),('x=[1]\nprint(len(dmatrix("1 + x",{"x":x})))',2),('print(len(dmatrix("1 + x",{"x":[None]})))',1),('print(len(dmatrix("1 + x",{"x":[True]})))',1),('print(len(dmatrix("1 + x",{"x":["1"]})))',1),('print(len(dmatrix("1 + x",{"x":[1j]})))',1),('print(len(dmatrix("1 + x",{"x":[1e999]})))',1),('print(len(dmatrix("1 + x",{"x":[float("nan")]})))',1),('print(len(dmatrix("1 + x",{"x":[1000001]})))',1),('print(len(dmatrix("1 + x",{"x":[-1000001.0]})))',1),('print(len(dmatrix("1 + x",{"x":[99999999999999999999999999999999999]})))',1),('print(len(dmatrix("1 + x",{"x":[-(-1)]})))',1),('print(len(dmatrix("1 + x",{"x":[1+0]})))',1),('print(len(dmatrix("1 + x",{"x":[open("MUST_NOT_EXIST","w")]})))',1),('print(len(dmatrix("1 + x",{"x":['+','.join(['0']*257)+']})))',1),('print(len(dmatrix("1 + x",x={"x":[1]})))',1),('print(len(dmatrix("1 + x",{"x":[1]},eval_env=1)))',1),('print(len(dmatrix("1 + x",{"x":[1]},return_type="dataframe")))',1),('print(len(dmatrix("1 + x",{"x":[1]},NA_action="raise")))',1),('print(len(dmatrix(formula_like="1 + x",data={"x":[1]})))',1),('print(dmatrix("1 + x",{"x":[1]}))',1),('print(str(dmatrix("1 + x",{"x":[1]})))',1),('print(bool(dmatrix("1 + x",{"x":[1]})))',1),('m=dmatrix("1 + x",{"x":[1]})\nprint(m==m)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m is m)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m+m)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m.shape)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m.dtype)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m.design_info.column_names)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m.tolist())',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m[0,1])',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(float(m[0]))',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(float(m[0:1,0]))',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(float(m[True,0]))',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(float(m[0,0.0]))',2),('m=dmatrix("1 + x",{"x":[1]})\ni=0\nprint(float(m[i,0]))',3),('m=dmatrix("1 + x",{"x":[1]})\nprint(float(m[9223372036854775808,0]))',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(m.shape[-9223372036854775809])',2),('m=dmatrix("1 + x",{"x":[1]})\nm[0,1]=3',2),('m=dmatrix("1 + x",{"x":[1]})\nm.append(1)',2),('m=dmatrix("1 + x",{"x":[1]})\nfor v in m:\n    print(v)',2),('m=dmatrix("1 + x",{"x":[1]})\nprint(list(m))',2),('from patsy import dmatrices',1),('from patsy import *',1),('from patsy import dmatrix as len',1),('import patsy as float',1),('import patsy.highlevel',1),('dmatrix=1',1),('__annotations__=dmatrix("1 + x",{"x":[1]})',1),('__builtins__=dmatrix("1 + x",{"x":[1]})',1),('def f()->float:\n    return float(dmatrix("1 + x",{"x":[1]})[0,0])\nprint(f())',2)]
GOOD='from patsy import dmatrix\nfrom patsy import dmatrix as D\nimport patsy\nimport patsy as P\nm=dmatrix("1 + x",{"x":[-2.5,-0.0,3]})\na=m\nm=D("1 + x",data={"x":[]})\nprint(len(a),a.shape[0],a.shape[-1],len(m),m.shape[-2],m.shape[1])\nprint(float(a[0,0]),float(a[0,1]),float(a[1,-1]),float(a[-1,-1]))\nprint(float(patsy.dmatrix("1 + x",{"x":[1]})[0,0]),float(P.dmatrix("1 + x",data={"x":[2]})[0,1]))\n'
GOLD=b'3 3 2 0 0 2\n1.0 -2.5 -0.0 3.0\n1.0 2.0\n'


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',required=True,type=P.Path);p.add_argument('--converter',default=P.Path(__file__).resolve().parents[1]/'py2rust.py',type=P.Path);p.add_argument('--rustc',default='rustc');a=p.parse_args();refdir=a.reference.resolve();conv=a.converter.resolve()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 e={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')};e.update(PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',PYTHONUTF8='1')
 native={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'};stats=dict(cases=0,binaries=0,projections=0,bytes=0,atomic=0,runtime=0,unused=0);digest=hashlib.sha256()
 def run(argv,d,env=e):return sp.run(list(map(str,argv)),cwd=d,env=env,capture_output=True,timeout=140,stdin=sp.DEVNULL)
 with tempfile.TemporaryDirectory() as td:
  d=P.Path(td);ref=d/'reference';ref.mkdir()
  for file,(sha,count) in PINS.items():
   wheel=refdir/file;assert hashlib.sha256(wheel.read_bytes()).hexdigest()==sha,file
   with zipfile.ZipFile(wheel) as z:
    assert z.testzip() is None and sum(not i.is_dir() for i in z.infolist())==count,file
    for i in z.infolist():
     q=P.PurePosixPath(i.filename);assert not q.is_absolute() and '..' not in q.parts and not stat.S_ISLNK(i.external_attr>>16)
     if i.is_dir():continue
     target=ref.joinpath(*q.parts);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(i))
    for i in z.infolist():
     if not i.is_dir():assert (ref/i.filename).read_bytes()==z.read(i)
  src=d/'input.py';rs=d/'native.rs';exe=d/'program';prefix='import sys\nsys.path.insert(0,'+repr(str(ref))+')\nimport patsy,numpy,packaging\nassert (patsy.__version__,numpy.__version__,packaging.__version__)==("1.0.3","2.5.5","26.2")\n'
  def oracle(s):
   src.write_text(prefix+s);return run([sys.executable,'-S',src],d)
  def both(s,golden=None):
   want=oracle(s);assert want.returncode==0 and not want.stderr,want
   if golden is not None:assert want.stdout==golden,want.stdout
   src.write_text(s);r=run([sys.executable,conv,src,'-o',rs],d);assert r.returncode==0 and not r.stderr,r
   assert b'mod py_patsy' in rs.read_bytes()
   for flags in ([],['-O']):
    b=run([a.rustc,'--edition=2021',*flags,rs,'-o',exe],d);assert b.returncode==0,b.stderr
    g=run([exe],d,native);assert g.returncode==0 and not g.stderr,g
    if golden is not None:assert g.stdout==golden,g.stdout
    x=struct.pack('<'+'d'*len(g.stdout.split()),*map(float,g.stdout.split()));y=struct.pack('<'+'d'*len(want.stdout.split()),*map(float,want.stdout.split()));assert x==y,(s,g.stdout,want.stdout)
    stats['binaries']+=1;stats['projections']+=len(g.stdout.split());stats['bytes']+=len(g.stdout);digest.update(g.stdout)
  both(GOOD,GOLD)
  r=random.Random(264);boundary=[-1000000,1000000,-0.0,0.0,-0.125,0.125,5e-324,-5e-324,sys.float_info.min,-sys.float_info.min,math.nextafter(1.,2.),math.nextafter(1.,0.),0.3333333333333333]
  arrays=[[],boundary,list(range(256))]+[[r.choice(boundary) if i%2==0 else r.uniform(-1e6,1e6) for i in range(n)] for n in range(1,33)]
  for batch in range(0,len(arrays),6):
   s=HEAD+'import patsy as P\n'
   for t,v in enumerate(arrays[batch:batch+6]):
    name='x'+str(t); data=repr({'x':v});s+=f'{name}=P.dmatrix("1 + x",data={data})\nprint(len({name}),{name}.shape[-2],{name}.shape[-1])\n'
    for i in range(len(v)):
     if len(v)>64 and i not in (0,1,63,127,255):continue
     s+=f'print(float({name}[{i},0]),float({name}[{i},1]),float({name}[{i-len(v)},-1]))\n'
    stats['cases']+=1
   both(s)
  for s,msg in B:
   want=oracle(HEAD+s+'\n');assert want.returncode!=0 and msg.encode() in want.stderr,want
   src.write_text(HEAD+s+'\n');c=run([sys.executable,conv,src,'-o',rs],d);assert c.returncode==0,c
   for flags in ([],['-O']):
    b=run([a.rustc,'--edition=2021',*flags,rs,'-o',exe],d);assert b.returncode==0,b.stderr
    g=run([exe],d,native);assert g.returncode!=0 and not g.stdout and msg.encode() in g.stderr and b'input.py:2:' in g.stderr,g
    stats['runtime']+=1
  for s,_ in R:
   src.write_text(HEAD+s+'\n');sentinel=d/'MUST_NOT_EXIST'
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    g=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rs])],d) if mode=='stdout' else run([sys.executable,conv,src,'-o',rs],d)
    assert g.returncode!=0 and g.stderr and not g.stdout,(s,g)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),s
    assert not sentinel.exists();stats['atomic']+=1
  src.write_text('print(1)\n');x=run([sys.executable,conv,src],d);src.write_text(HEAD+'print(1)\n');y=run([sys.executable,conv,src],d);assert x.returncode==y.returncode==0 and x.stdout==y.stdout and b'mod py_patsy' not in y.stdout;stats['unused']=1
 print(json.dumps(stats),digest.hexdigest(),'actual pinned Python and native debug/-O bit-exact (sample stdout exact)')
if __name__=='__main__':main()
