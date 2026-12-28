"""Official pinned wheel, synthetic bounded one-required-equality workflows."""
import argparse,hashlib,json,os,pathlib as P,random,subprocess as sp,sys,tempfile,zipfile
PIN='f6008a4919fdbc0b0097089f67a1eb55d950ed7e90ce2cc3e640abadd2757a04'
WHEEL='kiwisolver-1.4.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl'
H='import kiwisolver as K\nfrom kiwisolver import Variable as V, Solver as S\n'
B='x=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\n'
R=[('print(V("x"))\n', 3), ('x=V("x")\ns=S()\ns.addConstraint(x == True)\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x == 1.5)\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x == 1000001)\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x == open("MUST_NOT_EXIST","w"))\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x >= 3)\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x == 3)\ns.addConstraint(x == 4)\ns.updateVariables()\nprint(x.value())\n', 6), ('x=V("x")\ns=S()\ns.addConstraint(x == 3)\nprint(x.value())\nprint(x.value())\n', 7), ('x=V("x")\ns=S()\ns.addConstraint(x == 3)\ns.updateVariables()\n', 6), ('x=V("x")\nx=S()\nx.addConstraint(x == 3)\nx.updateVariables()\nprint(x.value())\n', 4), ('x=V("é")\ns=S()\ns.addConstraint(x == 1)\ns.updateVariables()\nprint(x.value())\n', 3), ('x=V("x")\ns=S(1)\ns.addConstraint(x == 1)\ns.updateVariables()\nprint(x.value())\n', 4), ('x=V("x")\ns=S()\ny=x\ns.addConstraint(x == 1)\ns.updateVariables()\nprint(x.value())\n', 5), ('print=1\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\n', 3), ('from kiwisolver import Variable as print\n', 3), ('x=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\nx=V("position")\ns=S()\nprint(x.value())\ns.addConstraint(x == -7)\nprint(x.value())\ns.updateVariables()\nprint(x.value())\n', 115), ('x=V("x")\ns=S()\ns.addConstraint(3 == x)\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x == -(-2))\ns.updateVariables()\nprint(x.value())\n', 5), ('x=V("x")\ns=S()\ns.addConstraint(x == 1e309)\ns.updateVariables()\nprint(x.value())\n', 5)]
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',required=True,type=P.Path);ap.add_argument('--extracted',required=True,type=P.Path)
 ap.add_argument('--converter',default=P.Path(__file__).resolve().parents[1]/'py2rust.py',type=P.Path);ap.add_argument('--rustc',default='rustc');args=ap.parse_args()
 wheel=args.reference.resolve();ref=args.extracted.resolve();conv=args.converter.resolve();assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 assert wheel.name==WHEEL and hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 with zipfile.ZipFile(wheel) as z:
  members=[m for m in z.infolist() if not m.is_dir()];assert len(members)==10
  for m in members:
   assert not P.Path(m.filename).is_absolute() and '..' not in P.Path(m.filename).parts
   target=ref/m.filename;assert target.is_file() and not target.is_symlink() and target.read_bytes()==z.read(m),m.filename
  assert {x.relative_to(ref).as_posix() for x in ref.rglob('*') if x.is_file()}=={m.filename for m in members}
 env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')};env.update(PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',PYTHONUTF8='1')
 refenv=env|{'PYTHONPATH':str(ref)};native={'PATH':'/nonexistent','LC_ALL':'C.UTF-8'};rng=random.Random(260);stats=dict(runs=0,bytes=0,atomic=0,groups=0,unused=0);digest=hashlib.sha256()
 def run(argv,d,e=env):return sp.run(list(map(str,argv)),cwd=d,env=e,capture_output=True,timeout=140,stdin=sp.DEVNULL)
 with tempfile.TemporaryDirectory() as td:
  d=P.Path(td);ver=run([sys.executable,'-S','-c','import kiwisolver,importlib.metadata as m;assert kiwisolver.__version__==m.version("kiwisolver")=="1.4.9";print(kiwisolver.__file__)'],d,refenv)
  assert (ver.returncode,ver.stdout.decode().strip())==(0,str(ref/'kiwisolver/__init__.py')),ver.stderr
  src=d/'t.py';rs=d/'t.rs';binary=d/'t'
  def both(s):
   src.write_text(H+s);r=run([sys.executable,conv,src,'-o',rs],d);assert r.returncode==0,r.stderr
   assert b'mod py_kiwisolver' in rs.read_bytes();refout=run([sys.executable,'-S',src],d,refenv);assert refout.returncode==0 and not refout.stderr,refout.stderr
   for flags in ([],['-O']):
    r=run([args.rustc,'--edition=2021',*flags,rs,'-o',binary],d);assert r.returncode==0,r.stderr
    got=run([binary],d,native);assert (got.returncode,got.stdout,got.stderr)==(0,refout.stdout,b''),(got,refout)
    stats['runs']+=1;stats['bytes']+=len(got.stdout);digest.update(got.stdout)
  values=['-0.0','+0.0','0','-0','-1000000','1000000.0','+1000000','-1000000.0','-1.0','1','+1.0','1e6','-1e6','0x10','0b10101','0o17']
  values.extend(repr(rng.randint(-1000000,1000000)) if i%2 else repr(float(rng.randint(-1000000,1000000))) for i in range(80))
  for start in range(0,len(values),16):
   lines=[]
   for idx,val in enumerate(values[start:start+16]):
    label='a'*64 if idx==0 else 'x_'+str(idx);v='x';s='sol';ctor='K.Variable' if idx%2 else 'V';solver='K.Solver' if idx%2 else 'S'
    lines.extend([f'{v}={ctor}({label!r})',f'{s}={solver}()'])
    if idx%2==0:lines.append(f'print({v}.value())')
    lines.append(f'{s}.addConstraint({v} == {val})')
    if idx%3==0:lines.append(f'print({v}.value())')
    lines.extend([f'{s}.updateVariables()',f'print({v}.value())']);stats['groups']+=1
   both('\n'.join(lines)+'\n')
  for s,_ in R:
   src.write_text(H+s)
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert r.returncode!=0 and r.stderr and not r.stdout,(s,r)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),s
    assert not (d/'MUST_NOT_EXIST').exists();stats['atomic']+=1
  src.write_text('print(1)\n');a=run([sys.executable,conv,src],d);src.write_text(H+'print(1)\n');b=run([sys.executable,conv,src],d)
  assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_kiwisolver' not in b.stdout;stats['unused']+=1
 print(json.dumps(stats),digest.hexdigest(),'actual Rust debug and optimized output matches pinned reference')
if __name__=='__main__':main()
