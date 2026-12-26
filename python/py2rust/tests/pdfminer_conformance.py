"""Pinned PDFMiner synthetic one-page canonical PDF layout parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path,PurePosixPath
PINS={
 "pdfminer_six":"366585ba97e80dffa8f00cebe303d2f381884d8637af4ce422f1df3ef38111a9",
 "charset_normalizer":"e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6",
 "cryptography":"aed7bd2c5880af4e8dca50e56433c2f796a024fd6320f6eec904e228fccecae9",
 "cffi":"c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf",
 "pycparser":"b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992",
}
ROOT=Path(__file__).resolve().parents[1]
IMPORTS="import pdfminer.high_level\nimport pdfminer.high_level as M\nfrom pdfminer import high_level as H\nfrom pdfminer.high_level import extract_text as E\nimport io\nfrom io import BytesIO as B\n"
HEADER = b"%PDF-1.4\n"
OBJECTS = (
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
    b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
)
CONTENT_START=b"BT\n/F1 12 Tf\n72 720 Td\n("
CONTENT_END=b") Tj\nET\n"
def make(text):
    assert isinstance(text,bytes) and 1<=len(text)<=256 and all(32<=c<=126 and c not in b"()\\" for c in text)
    pdf=bytearray(HEADER);offsets=[]
    stream=CONTENT_START+text+CONTENT_END
    last=b"5 0 obj\n<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"endstream\nendobj\n"
    for obj in (*OBJECTS,last):
        offsets.append(len(pdf));pdf+=obj
    xref=len(pdf)
    pdf+=b"xref\n0 6\n0000000000 65535 f \n"
    for off in offsets:pdf+=f"{off:010d} 00000 n \n".encode()
    pdf+=b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(xref).encode()+b"\n%%EOF\n"
    return bytes(pdf)
def expr(wire,ctor='E',stream='B'):return f'{ctor}({stream}({wire!r}))'
def texts():
 allowed=[v for v in range(32,127) if v not in b"()\\"]
 yield from (b'Hello World',b' ',b'   ',b' A',b'A ',b'  A  ',b'A  B',b'W'*256,b' '*256,b'!' + b' '*254+b'!',bytes(allowed))
 for b in allowed:
  yield bytes([b]);yield bytes([b])*256
 for n in range(1,257):yield b' '*n
 rng=random.Random(1992026)
 for i in range(450):
  n=rng.randrange(1,257)
  t=bytes(rng.choice(allowed if i%2 else allowed+[32]*30) for _ in range(n))
  yield t
def malformed():
 good=make(b'Hello World')
 yield b'';yield b'bad';yield good+b'\n';yield good[:-1];yield good[:100]
 for i in (0,8,32,55,120,286,320,len(good)-10,len(good)-1):
  b=bytearray(good);b[i]^=1;yield bytes(b)
 for a,b in [(b'%PDF-1.4',b'%PDF-1.5'),(b'/Type /Catalog',b'/Type /Catalog /OpenAction 5 0 R'),
             (b'/Type /Page ',b'/Type /Page /Annots [] '),(b'/Helvetica',b'/Courier'),
             (b'/Encoding /WinAnsiEncoding',b'/Encoding /MacRomanEncoding'),
             (b'/Length ',b'/Filter /FlateDecode /Length '),(b'Hello World',b'Hello (orld'),
             (b'Hello World',b'Hello \\orld'),(b'Hello World',b'Hello\x00orld'),
             (b'Hello World',b'Hello\xfforld'),(b'Hello World',b''),
             (b'Hello World',b'A'*257),(b'Hello World',b'<414243>'),
             (b'Hello World',b'Hello\nWorld'),(b'72 720 Td',b'72 710 Td'),
             (b'/F1 12 Tf',b'/F1 10 Tf'),(b') Tj\nET',b') TJ\nET'),
             (b'0000000000 65535 f ',b'0000000001 65535 f '),(b'/Size 6',b'/Size 7'),
             (b'/Root 1 0 R',b'/Root 2 0 R'),(b'%%EOF',b'%%EOF\n%trailing'),
             (b'xref\n0 6',b'xref\n1 5'),(b'trailer\n',b'trailer\r\n')]:
  assert a in good;yield good.replace(a,b,1)
 yield good.replace(b'\n',b'\r\n')
 yield b'x'*1025
def atomic_statements():
 wire=make(b'Hello')
 yield from [f'E({wire!r})',f'E("{wire[:4]!r}")',f'E(B({wire!r}),page_numbers=[0])',f'E(B({wire!r}),maxpages=1)',
             f'E(B({wire!r}),password="")',f'E(B({wire!r}),caching=True)',f'E(B({wire!r}),codec="utf-8")',
             f'E(B({wire!r}),laparams=None)',f'E(B({wire!r}),0)',f'E(pdf_file=B({wire!r}))',f'E(*[B({wire!r})])',
             f'E(B({wire!r}),**{{}})',f'E(B(initial_bytes={wire!r}))',f'E(B({wire!r},0))',f'E(B({wire!r}+b""))',
             f'E(B(*[{wire!r}]))','E()','E(B())','E(B("PDF"))','E(B(None))','E("MUST_NOT_EXIST")','E(open("MUST_NOT_EXIST","w"))',
             f'wire={wire!r}\nE(B(wire))',f's=B({wire!r})\nE(s)',
             'from pdfminer.high_level import *','from pdfminer.high_level import extract_pages','from pdfminer import extract_text',
             'import pdfminer','import pdfminer.high_level as print','from pdfminer.high_level import extract_text as __builtins__','E=2','H=2','M=2','pdfminer=2']
 for bad in malformed():yield expr(bad)
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference',type=Path,required=True);ap.add_argument('--charset-normalizer',type=Path,required=True);ap.add_argument('--cryptography',type=Path,required=True);ap.add_argument('--cffi',type=Path,required=True);ap.add_argument('--pycparser',type=Path,required=True);ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py');args=ap.parse_args()
 wheels={'pdfminer_six':args.reference.resolve(),'charset_normalizer':args.charset_normalizer.resolve(),'cryptography':args.cryptography.resolve(),'cffi':args.cffi.resolve(),'pycparser':args.pycparser.resolve()}
 for k,p in wheels.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[k]
 converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
 env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 sha=hashlib.sha256();count=compiles=atomics=outbytes=0
 with tempfile.TemporaryDirectory(prefix='aor-pdfminer-') as tmp:
  folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
  ref=folder/'reference';ref.mkdir()
  for k,p in wheels.items():
   with zipfile.ZipFile(p) as z:
    for member in z.namelist():
     prefix=('pdfminer/','pdfminer_six-20260107.dist-info/') if k=='pdfminer_six' else ((k+'/','_cffi_backend.') if k=='cffi' else (k+'/',))
     if member.startswith(prefix) and '..' not in PurePosixPath(member).parts:z.extract(member,ref)
  refenv=env|{"PYTHONPATH":str(ref)}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
  probe=run([sys.executable,'-S','-c',"import pdfminer,charset_normalizer,cryptography,cffi,pycparser,sys; assert pdfminer.__version__=='20260107'; assert charset_normalizer.__version__=='3.5.3' and cryptography.__version__=='51.0.1' and cffi.__version__=='2.1.1' and pycparser.__version__=='3.00'; assert all(sys.argv[1] in m.__file__ for m in (pdfminer,charset_normalizer,cryptography,cffi,pycparser))",str(ref)],refenv);require(probe)
  values=list(texts())
  for start in range(0,len(values),24):
   snippets=[]
   for j,t in enumerate(values[start:start+24]):
    ctor=['pdfminer.high_level.extract_text','M.extract_text','H.extract_text','E'][j%4];stream=['io.BytesIO','B'][j%2]
    snippets.append('print('+expr(make(t),ctor,stream)+',end="")')
   src.write_text(IMPORTS+'\n'.join(snippets)+'\n',encoding='utf-8')
   want=run([sys.executable,'-S',src],refenv);require(want);assert not want.stderr
   tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_pdfminer' in rust.read_bytes() and rust.read_bytes().count(b'mod py_pypdf {')==1
   src.unlink()
   for opt in ('0','3'):
    require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
    got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
    sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
   count+=len(values[start:start+24])
  for line in atomic_statements():
   src.write_text(IMPORTS+line+'\n')
   for mode in ('stdout','new','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'old')
    r=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])])
    assert r.returncode!=0 and not r.stdout and b'input.py:' in r.stderr,(line[:100],r.returncode,r.stderr)
    assert rust.read_bytes()==b'old' if mode=='existing' else not rust.exists()
    assert not (folder/'MUST_NOT_EXIST').exists();atomics+=1
  src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
  for decl in ('import pdfminer.high_level\n','import pdfminer.high_level as M\n','from pdfminer import high_level\n','from pdfminer import high_level as H\n','from pdfminer.high_level import extract_text\n','from pdfminer.high_level import extract_text as E\n'):
   src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got);assert got.stdout==plain.stdout and b'mod py_pdfminer' not in got.stdout and b'mod py_pypdf' not in got.stdout
 print(f'PASS {count} canonical reference PDFs, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {atomics} atomic rejects, 6 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
