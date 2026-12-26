"""Pinned fpdf2 semantic PDF generation vs compiled native Rust Base64."""
import argparse,base64,hashlib,io,json,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "fpdf2-2.9.0-py3-none-any.whl":"e57f9eb183a61bbfc1a16ccb3eb68654f9ef3de0d9a78e37015a0df2eb29ab89",
 "fonttools-4.69.1-py3-none-any.whl":"20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835",
 "pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":"42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
 "pypdf-7.4.2-py3-none-any.whl":"50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import base64\nfrom base64 import b64encode as E\nfrom fpdf import FPDF as F\nimport fpdf as f\nimport fpdf\n"
ALPHABET="".join(chr(i) for i in list(range(32,127))+list(range(160,256)))
PDF_HEADER=b"%PDF-1.4\n"
OBJECTS=(
 b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
 b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
 b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
 b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n")
def canonical(text):
    assert isinstance(text,str) and 1<=len(text)<=256 and all(c in ALPHABET for c in text)
    escaped=b"".join((b"\\%03o"%b if b>=160 else (b"\\"+bytes([b]) if b in b"()\\" else bytes([b]))) for b in text.encode("latin-1"))
    stream=b"BT\n/F1 12 Tf\n31.18 754.05 Td\n("+escaped+b") Tj\nET\n"
    objs=(*OBJECTS,b"5 0 obj\n<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"endstream\nendobj\n")
    offsets=[len(PDF_HEADER)+sum(map(len,objs[:i])) for i in range(5)]
    body=PDF_HEADER+b"".join(objs)
    return body+b"xref\n0 6\n0000000000 65535 f \n"+b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)+b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(len(body)).encode()+b"\n%%EOF\n"
def cases():
    yield from ["Hello PDF!", " ", "   ", " x  y ", ALPHABET," "*256,"W"*256,"ÿ"*256,"("*256,"\\"*256,"þÿ","ÿþAB","þÿé","ï»¿a","/OpenAction /JavaScript are text only","()\\ /JS éç\xa0"]
    yield from ALPHABET
    rng=random.Random(2022026)
    for _ in range(352):yield "".join(rng.choices(ALPHABET,k=rng.randint(1,256)))
def group(text,i=0):
    p="p" if i%2==0 else "pdf2"
    ctor,enc=[("F","base64.b64encode"),("f.FPDF","E"),("fpdf.FPDF","E")][i%3]
    opts=["unit='pt',format='Letter'","format='Letter',unit='pt'"][i%2]
    cell=[f"w=0,h=12,text={text!r}",f"text={text!r},h=12,w=0"][i%2]
    return (f"{p}={ctor}({opts})\n{p}.add_page()\n{p}.set_font('Helvetica',size=12)\n"
            f"{p}.cell({cell})\nprint({enc}({p}.output()).decode('ascii'))\n")
def rejects():
    s=group("hello");out=[]
    for a,b in [
        ("F(unit=", "F(orientation='L',unit="),("unit='pt'","unit='mm'"),("unit='pt'","unit=1"),
        ("format='Letter'","format='A4'"),("format='Letter'","format=(612,792)"),("unit='pt',",""),
        ("F(unit=","F('P',unit="),("p.add_page()","p.add_page(format='A4')"),
        ("p.add_page()","p.add_page(1)"),("set_font('Helvetica'","set_font('Courier'"),
        ("size=12","size=12.0"),("size=12","size=True"),("size=12","size=13"),("size=12","size=+12"),
        ("size=12","size=12,style='B'"),("w=0","w=False"),("w=0","w=1"),("w=0","w=0.0"),
        ("h=12","h=13"),("h=12","h=12.0"),("h=12","h=+12"),("text='hello'","txt='hello'"),
        ("text='hello'","text='hello',link='https://invalid.invalid'"),("'hello'","''"),("'hello'","b'hello'"),
        ("'hello'","'x\\ny'"),("'hello'","'\\x7f'"),("'hello'","'\\x80'"),("'hello'","'Ā'"),
        ("'hello'","'😀'"),("'hello'","'\\ud800'"),("'hello'",repr("ÿ"*257)),
        ("p.output()","other.output()"),("p.output()","p.output('MUST_NOT_EXIST')"),
        ("p.output()","p.output(dest='S')"),("p.output()","p.getvalue()"),
        ("decode('ascii')","decode('utf-8')"),("decode('ascii')","decode()"),("decode('ascii')","decode(encoding='ascii')"),
        ("print(","len("),("decode('ascii'))","decode('ascii'),end='')"),("print(base64","out=print(base64"),
        ("p.set_font","other.set_font"),("p.cell","other.cell"),("p.add_page","other.add_page"),
        ("p=F","F=F"),("p=F","__annotations__=F"),("p=F","print=F")
    ]:
        assert a in s,a;out.append(s.replace(a,b,1))
    out += [s+"print(p.output())\n",s+"print(1)\n","print(1)\n"+s,"x=1\n"+s,
            s.replace("p.set_font('Helvetica',size=12)\n",""),s.replace("p.add_page()\n",""),
            s.replace("p.cell(w=0,h=12,text='hello')\n","p.cell(w=0,h=12,text='hello')\np.cell(w=0,h=12,text='hello')\n"),
            "x='hello'\n"+s.replace("'hello'","x"),"def f2()->int:\n    return 1\n"+s,
            "import os\n"+s, "from fpdf import FPDF as print\n"+s,
            "from fpdf import *\n"+s,"from fpdf import FPDF as __builtins__\n"+s,
            "print=1\n"+s, "F=1\n"+s,"p=F()\n",s*17]
    return out
# Reference parser only sees safe synthetic FPDF and exact canonically verified native outputs.
DECODER="""import sys,io,base64,json
from pypdf import PdfReader
from pypdf.generic import ContentStream
for line in sys.stdin.buffer:
 wire=base64.b64decode(line.strip(),validate=True)
 reader=PdfReader(io.BytesIO(wire))
 assert len(reader.pages)==1
 page=reader.pages[0]
 runs=[]
 def visit(t,cm,tm,font,sz):
  if t:runs.append([t,list(cm),list(tm),str(font.get('/BaseFont')) if font else None,sz])
 text=page.extract_text(visitor_text=visit)
 assert len(runs)==1 and runs[0][0]==text
 ops=ContentStream(page.get_contents(),reader).operations
 raw=[o[0].original_bytes.hex() for o,op in ops if op==b'Tj']
 font=page['/Resources']['/Font']['/F1']
 print(json.dumps([len(reader.pages),[float(x) for x in page.mediabox],text,runs,raw,str(font['/Encoding'])],ensure_ascii=True,separators=(',',':')))
"""
def expected(text):
    return [1,[0.,0.,612.,792.],text,[[text,[1.,0.,0.,1.,0.,0.],[1.,0.,0.,1.,31.18,754.05],"/Helvetica",12.]],[text.encode("latin-1").hex()],"/WinAnsiEncoding"]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheels=[a.reference.resolve()/n for n in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-fpdf-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import fpdf,pypdf,PIL,fontTools,sys; assert all(sys.argv[1] in m.__file__ for m in (fpdf,pypdf,PIL,fontTools)); print(fpdf.__version__,pypdf.__version__,PIL.__version__,fontTools.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"2.9.0 7.4.2 13.0.0 4.69.1\n"
        dec=folder/"decode.py";dec.write_text(DECODER)
        for start in range(0,len(docs),16):
            batch=docs[start:start+16]
            src.write_text(HEADER+"".join(group(c,start+i) for i,c in enumerate(batch)))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            decoded=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=want.stdout,capture_output=True,timeout=120);require(decoded)
            oracle=[json.loads(line) for line in decoded.stdout.splitlines()]
            assert oracle==[expected(text) for text in batch],(batch,oracle)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_fpdf" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout.endswith(b"\n")
                lines=got.stdout.splitlines();assert len(lines)==len(batch)
                for line,text in zip(lines,batch):
                    pdf=base64.b64decode(line,validate=True)
                    assert base64.b64encode(pdf)==line and pdf==canonical(text)
                    sha.update(pdf);total+=len(pdf)
                observed=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=got.stdout,capture_output=True,timeout=120);require(observed);assert observed.stdout==decoded.stdout
                runs+=1
        for stmt in rejects():
            src.write_text(HEADER+stmt)
            for mode in ("stdout","absent","existing"):
                rust.unlink(missing_ok=True)
                if mode=="existing":rust.write_bytes(b"UNCHANGED")
                got=run([sys.executable,converter,src,*([] if mode=="stdout" else ["-o",rust])],folder)
                assert got.returncode and not got.stdout and b"Traceback" not in got.stderr,(stmt[:200],mode,got.stdout[-800:],got.stderr)
                if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
                else:assert not rust.exists()
                assert not (folder/"MUST_NOT_EXIST").exists()
                reject_count+=1
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for h in HEADER.splitlines()[2:]+["from fpdf import FPDF"]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_fpdf" not in b.stdout
    print(f"PASS FPDF: {len(docs)} synthetic PDFs, {runs} actual binaries, {total} validated canonical PDF bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
