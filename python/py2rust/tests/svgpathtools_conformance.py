"""Pinned svgpathtools 1.8.0 strict single-segment path length parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path,PurePosixPath
PINS={
 'svgpathtools':'783f6d32b37e1d6090fb31d56e6925909682b24ed50c361119a732d1a2c646f2',
 'numpy':'704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507',
 'scipy':'f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218',
 'svgwrite':'bb6b2b5450f1edbfa597d924f9ac2dd099e625562e492021d7dd614f65f8a22d',
}
ROOT=Path(__file__).resolve().parents[1]
HEADER='import svgpathtools\nimport svgpathtools as S\nfrom svgpathtools import parse_path as P\n'
def expr(source,ctor='P'):return f'{ctor}({source!r}).length()'
def docs():
 yield from ('M 0 0 L 3 4','M 0 0 L 0 0','M -1024 -1024 L 1024 1024','M 1024 -1024 L -1024 1024',
             ' M +0 -0 L -1024 +1024 \n','M\t-1024 \r\n1024 L 1024 -1024','M 1 1 L 2 2',
             'M 1024 0 L -1024 0','M 0 -1024 L 0 1024','M -0 +0 L +0 -0','M 5 7 L 2 3',
             'M 1 2 L 3 4'+' '*117)
 rng=random.Random(1932026)
 values=(-1024,-1023,-100,-10,-1,0,1,2,3,4,5,10,1023,1024)
 for x in values:
  for y in values:yield f'M 0 0 L {x} {y}'
 for _ in range(900):
  coords=[rng.randrange(-1024,1025) for i in range(4)]
  toks=['M',*[(('+' if v>=0 and rng.randrange(3)==0 else '')+str(v)) for v in coords[:2]],'L',
             *[(('+' if v>=0 and rng.randrange(3)==0 else '')+str(v)) for v in coords[2:]]]
  ws=[' ','\t','\n','\r','  ','\r\n',' \t ']
  yield rng.choice(['',' ','\r\n'])+''.join(a+(rng.choice(ws) if i<5 else '') for i,a in enumerate(toks))+rng.choice(['',' ','\t\r\n'])
def atomic_statements():
 base='P("M 0 0 L 3 4")'
 yield from ['P()',base,base+'.point(0)',base+'.length(0,1)',base+'.length(error=1e-6)',base+'.length(min_depth=1)',
             'P(pathdef="M 0 0 L 3 4").length()','P("M 0 0 L 3 4",0).length()','P("M 0 0 L 3 4",current_pos=0).length()',
             'P(*["M 0 0 L 3 4"]).length()','P(b"M 0 0 L 3 4").length()','P(None).length()','P(1).length()',
             'P("M 0 0 L 3 4"+"").length()','P(open("MUST_NOT_EXIST","w")).length()',
             'P("M 0 0 L 3 4\\u00a0").length()','P("M 0 0 L 3 4\\ud800").length()',expr('M 0 0 L 3 4'+' '*118),
             'x="M 0 0 L 3 4"\nP(x).length()','from svgpathtools import *','from svgpathtools import Path',
             'import svgpathtools as print','from svgpathtools import parse_path as __builtins__','P=2','S=2','svgpathtools=2']
def runtime_docs():
 yield from ('',' ','M','M 0','M 0 0','M 0 0 L','M 0 0 L 1','M 0 0 L 1 2 3','M 0 0 L 1 2 L 3 4',
             'M 0 0 L 1 2 M 3 4 L 5 6','M 0 0 L 1 2 Z','M 0 0 l 1 2','m 0 0 L 1 2',
             'M0 0 L1 2','M 0 0L 1 2','M 0,0 L 1,2','M 0 0 L 1.0 2','M .0 0 L 1 2','M 0 0 L 1e1 2',
             'M 0 0 L 01 2','M 00 0 L 1 2','M 0 0 L +01 2','M 0 0 L -00 2','M 0 0 L --1 2','M 0 0 L + 2',
             'M 0 0 L -1025 2','M 1025 0 L 1 2','M 0 0 L 9999 2','M 0 0 L 10000 2','M 0 0 L NaN 2',
             'M 0 0 L inf 2','M 0 0 L 3 4\x00','M 0\v0 L 3 4','M 0\f0 L 3 4','M 0 0 L 3\x1c4','M 0 0 H 3',
             'M 0 0 V 4','M 0 0 C 1 2 3 4 5 6','M 0 0 Q 1 2 3 4','M 0 0 A 1 2 0 0 0 3 4','M 0 0 3 4',
             'M 0 0 L +1+2','M 0 0 L 3 4 trailing','<path d="M 0 0 L 3 4"/>')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--numpy',type=Path,required=True);ap.add_argument('--scipy',type=Path,required=True);ap.add_argument('--svgwrite',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheels={'svgpathtools':args.reference.resolve(),'numpy':args.numpy.resolve(),'scipy':args.scipy.resolve(),'svgwrite':args.svgwrite.resolve()}
 for k,p in wheels.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[k]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",OPENBLAS_NUM_THREADS="1")
 sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-svgpathtools-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  ref=folder/'reference';ref.mkdir()
  for k,p in wheels.items():
   with zipfile.ZipFile(p) as z:
    for member in z.namelist():
     if member.startswith((k+'/',k+'.libs/')) and '..' not in PurePosixPath(member).parts:z.extract(member,ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import svgpathtools,numpy,scipy,svgwrite,sys; assert numpy.__version__=='2.5.5' and scipy.__version__=='1.18.1' and svgwrite.__version__=='1.4.3'; assert all(sys.argv[1] in m.__file__ for m in (svgpathtools,numpy,scipy,svgwrite))",str(ref)],refenv);require(probe)
  values=list(docs())
  for start in range(0,len(values),48):
   snippets=['print('+expr(t,['svgpathtools.parse_path','S.parse_path','P'][j%3])+')' for j,t in enumerate(values[start:start+48])]
   src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_svgpathtools' in rust.read_bytes()
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(values[start:start+48])
  for i,t in enumerate(runtime_docs()):
   src.write_text(HEADER+'print('+expr(t)+')\n');require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    r=run([exe],env|{'PATH':''});assert r.returncode==1 and not r.stdout and b'svgpathtools subset path error' in r.stderr,(i,r.returncode,r.stderr)
    bad+=1
  for line in atomic_statements():
   src.write_text(HEADER+line+'\n')
   for mode in ('stdout','new','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'old')
    r=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])])
    assert r.returncode!=0 and not r.stdout and b'input.py:' in r.stderr,(line[:100],r.returncode,r.stderr)
    assert rust.read_bytes()==b'old' if mode=='existing' else not rust.exists()
    assert not (folder/'MUST_NOT_EXIST').exists();atomics+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
  for decl in ('import svgpathtools\n','import svgpathtools as S\n','from svgpathtools import parse_path\n','from svgpathtools import parse_path as P\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_svgpathtools' not in got.stdout
  # The pinned reference's Line.length is abs(complex delta) with default
  # unit parameter interval; verify raw f64 bits over the entire admitted
  # absolute integer delta domain, separately from actual generated stdout.
  native=(converter.parent/'native'/'svgpathtools.rs').read_text()
  rust.write_text('mod py_rt { pub type Pos=(); pub fn fail(_:Pos,m:&str)->! { panic!("{}",m) } }\nmod path {\n'+native+'\n}\n'
   +'use std::io::{self,Write}; fn main(){let mut o=io::BufWriter::new(io::stdout().lock()); for dx in 0..=2048 {for dy in 0..=2048 {let s=format!("M -1024 -1024 L {} {}",dx-1024,dy-1024); o.write_all(&path::parse(&s).unwrap().to_bits().to_le_bytes()).unwrap();}}}\n')
  expected=bytearray(2049*2049*8);i=0
  for dx in range(2049):
   for dy in range(2049):struct.pack_into('<d',expected,i,abs(complex(dx,dy)));i+=8
  for opt in ('0','3'):
   require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
   got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==expected
  bits_sha=hashlib.sha256(expected).hexdigest()
 print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}; 4198401 exhaustive absolute delta pairs per debug/opt exact f64 bits SHA {bits_sha}')
if __name__=='__main__':main()
