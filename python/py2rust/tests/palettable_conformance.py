"""Palettable 3.3.3 reference-only read-only Set1_3 RGB projections."""
import argparse,hashlib,json,os,pathlib as P,stat,subprocess as sp,sys,tempfile,zipfile
PIN='74e9e7d7fe5a9be065e02397558ed1777b2df0b793a6f4ce1a5ee74f74fb0caa'
H='from palettable.colorbrewer.qualitative import Set1_3 as P\nimport palettable.colorbrewer.qualitative as Q\nimport palettable.colorbrewer.qualitative\nfrom palettable.colorbrewer import qualitative as C\n'
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--reference',required=True,type=P.Path)
 ap.add_argument('--converter',default=P.Path(__file__).resolve().parents[1]/'py2rust.py',type=P.Path)
 ap.add_argument('--rustc',default='rustc')
 a=ap.parse_args();wheel=a.reference.resolve();conv=a.converter.resolve()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 assert wheel.name=='palettable-3.3.3-py2.py3-none-any.whl' and hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
 env.update(PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',PYTHONUTF8='1')
 native={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
 stats=dict(runs=0,bytes=0,atomic=0,runtime=0,unused=0)
 digest=hashlib.sha256()
 def run(argv,d,e=env):return sp.run(list(map(str,argv)),cwd=d,env=e,capture_output=True,timeout=140,stdin=sp.DEVNULL)
 with tempfile.TemporaryDirectory() as td:
  d=P.Path(td);ref=d/'wheel'; ref.mkdir()
  with zipfile.ZipFile(wheel) as z:
   assert z.testzip() is None and len(z.infolist())==148
   for i in z.infolist():
    p=P.PurePosixPath(i.filename);assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(i.external_attr>>16)
    t=ref/i.filename
    if i.is_dir():t.mkdir(parents=True,exist_ok=True)
    else:t.parent.mkdir(parents=True,exist_ok=True); t.write_bytes(z.read(i));assert t.read_bytes()==z.read(i)
  refenv=env|{'PYTHONPATH':str(ref)}
  v=run([sys.executable,'-S','-c','import palettable,importlib.metadata as m;assert palettable.__version__==m.version("palettable")=="3.3.3";print(palettable.__file__)'],d,refenv)
  assert (v.returncode,v.stdout.strip(),v.stderr)==(0,str(ref/'palettable/__init__.py').encode(),b''),v
  src=d/'t.py';rs=d/'t.rs';binary=d/'t'
  def both(s,error=None,line=None):
   src.write_text(H+s);r=run([sys.executable,conv,src,'-o',rs],d);assert r.returncode==0,(s,r.stderr)
   assert b'mod py_palettable' in rs.read_bytes()
   expected=run([sys.executable,'-S',src],d,refenv)
   if error is None:assert expected.returncode==0 and not expected.stderr,expected
   else:assert expected.returncode!=0 and expected.stderr.rstrip().endswith(error),expected
   for flags in ([],['-O']):
    r=run([a.rustc,'--edition=2021',*flags,rs,'-o',binary],d);assert r.returncode==0,r.stderr
    got=run([binary],d,native)
    if error is None:
     assert (got.returncode,got.stdout,got.stderr)==(expected.returncode,expected.stdout,expected.stderr),(got,expected)
     stats['runs']+=1;stats['bytes']+=len(got.stdout);digest.update(got.stdout)
    else:
     assert got.returncode!=0 and error in got.stderr and got.stdout==expected.stdout,(got,expected)
     assert f't.py:{line}:'.encode() in got.stderr,got.stderr
     stats['runtime']+=1
  bodies=['P.colors','Q.Set1_3.colors','palettable.colorbrewer.qualitative.Set1_3.colors','C.Set1_3.colors']
  for b in bodies:
   lines=[f'x={b}','a=x','r=x[-1]','old=r','print(x, len(x), bool(x), str(x))','r=a[0]','print(r,old,len(old),bool(old),str(old))']
   for row in range(-3,3):
    lines.append(f'print(a[{row}], len(a[{row}]), bool(a[{row}]), str(a[{row}]))')
    for col in range(-3,3):lines.append(f'print(a[{row}][{col}], {b}[{row}][{col}])')
   lines+=['print(a[-0][+0],a[+2][-3],old[-1])','print(a[0][0]+a[-1][-1])']
   both('\n'.join(lines)+'\n')
  for idx in [-16,3]:
   for exp in [f'P.colors[{idx}]',f'P.colors[0][{idx}]',f'P.colors[{idx}][{idx}]',f'len(P.colors[{idx}])']:
    both('print("before")\nprint('+exp+')\n',b'IndexError: list index out of range',6)
  cases=[
   ('print(P)',5),('print(P())',5),('print(P.hex_colors)',5),('print(P.mpl_colors)',5),
   ('print(Q.Set1_4.colors)',5),('print(Q.Set1_3)',5),('print(Q.Set1_3())',5),
   ('print(palettable.colorbrewer.qualitative.Set1_4.colors)',5),
   ('from palettable.colorbrewer.qualitative import Set1_4',5),('from palettable.colorbrewer.qualitative import *',5),
   ('import palettable',5),('from palettable import Set1_3',5),
   ('from palettable.colorbrewer.qualitative import Set1_3 as print',5),
   ('from palettable.colorbrewer.qualitative import Set1_3 as __annotations__',5),
   ('P=1',5),('Q=1',5),('P.colors=1',5),('x=P.colors\nx[0]=1',6),
   ('x=P.colors\nx[0][0]=42',6),('x=P.colors[0]\nx[0]=42',6),
   ('x=P.colors\nx.append(1)',6),('x=P.colors[0]\nx.append(42)',6),
   ('print(P.colors[True])',5),('print(P.colors[0][1.0])',5),('print(P.colors[0]["r"])',5),
   ('print(P.colors[None])',5),('print(P.colors[0:1])',5),('print(P.colors[0,0])',5),
   ('i=0\nprint(P.colors[i])',6),('print(P.colors[1+1])',5),('print(P.colors[-17])',5),('print(P.colors[16])',5),
   ('print(P.colors[open("MUST_NOT_EXIST","w")])',5),('print(P.colors==P.colors)',5),
   ('print(P.colors[0] is P.colors[0])',5),('print(P.colors+P.colors)',5),('print(P.colors*2)',5),
   ('for row in P.colors:\n    print(row)',5),('for v in P.colors[0]:\n    print(v)',5),
   ('print(list(P.colors))',5),('a,b,c=P.colors',5),('__builtins__=P.colors',5),('__annotations__=P.colors[0]',5),
   ('def f()->str:\n    return str(P.colors)\nprint(f())',6)]
  for s,line in cases:
   src.write_text(H+s+'\n')
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert r.returncode!=0 and r.stderr and not r.stdout,(s,r)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),s
    assert f't.py:{line}:'.encode() in r.stderr,(s,line,r.stderr)
    assert not (d/'MUST_NOT_EXIST').exists()
    stats['atomic']+=1
  src.write_text('print(1)\n');a0=run([sys.executable,conv,src],d)
  src.write_text(H+'print(1)\n');b0=run([sys.executable,conv,src],d)
  assert a0.returncode==b0.returncode==0 and a0.stdout==b0.stdout and b'mod py_palettable' not in b0.stdout;stats['unused']+=1
 print(json.dumps(stats), '4 import forms; 288 signed scalar projections per mode; exact CPython stdout and error class/message on standalone debug/optimized Rust; SHA256',digest.hexdigest())
if __name__=='__main__':main()
