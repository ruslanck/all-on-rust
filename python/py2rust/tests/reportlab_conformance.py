"""Pinned ReportLab semantic PDF generation vs native compiled Rust Base64."""
import argparse,base64,hashlib,io,json,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "reportlab-4.4.10-py3-none-any.whl":"5abc815746ae2bc44e7ff25db96814f921349ca814c992c7eac3c26029bf7c24",
 "charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl":"e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6",
 "pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":"42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
 "pypdf-7.4.2-py3-none-any.whl":"50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import io\nfrom io import BytesIO as B\nimport base64\nfrom base64 import b64encode as E\nfrom reportlab.pdfgen.canvas import Canvas as C\nfrom reportlab.pdfgen import canvas as cv\nimport reportlab.pdfgen.canvas as cv2\nimport reportlab.pdfgen.canvas\n"
ALPHABET="".join(chr(i) for i in range(32,127) if chr(i) not in "()\\")
PDF_HEADER=b"%PDF-1.4\n"
# Exact canonical native wire grammar. Independently assemble expected bytes,
# including each xref address and declared stream length.
OBJECTS=(
 b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
 b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
 b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
 b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n")
def canonical(text):
    assert isinstance(text,str) and 1<=len(text)<=256 and all(c in ALPHABET for c in text)
    stream=b"BT\n/F1 12 Tf\n72 720 Td\n("+text.encode("ascii")+b") Tj\nET\n"
    objs=(*OBJECTS,b"5 0 obj\n<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"endstream\nendobj\n")
    offsets=[len(PDF_HEADER)+sum(map(len,objs[:i])) for i in range(5)]
    body=PDF_HEADER+b"".join(objs)
    return body+b"xref\n0 6\n0000000000 65535 f \n"+b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)+b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(len(body)).encode()+b"\n%%EOF\n"
def cases():
    yield from ["Hello PDF!", " ", "   ", " x  y ", ALPHABET, ALPHABET*2," "*256,"W"*256,"a"*256,"/OpenAction /JavaScript are text only"]
    yield from ALPHABET
    rng=random.Random(2012026)
    for _ in range(218):yield "".join(rng.choices(ALPHABET,k=rng.randint(1,256)))
def group(text,i=0):
    buf,cv=("buf","c") if i%2==0 else ("buf2","c2")
    b,canvas,enc=[("io.BytesIO","C","base64.b64encode"),("B","cv.Canvas","E"),("B","cv2.Canvas","base64.b64encode"),("io.BytesIO","reportlab.pdfgen.canvas.Canvas","E")][i%4]
    opts=["pagesize=(612,792),invariant=1,pageCompression=0","invariant=1,pageCompression=0,pagesize=(612,792)"][i%2]
    return (f"{buf}={b}()\n{cv}={canvas}({buf},{opts})\n{cv}.setFont('Helvetica',12)\n"
            f"{cv}.drawString(72,720,{text!r})\n{cv}.save()\nprint({enc}({buf}.getvalue()).decode('ascii'))\n")
def rejects():
    s=group("hello");out=[]
    for a,b in [
        ("io.BytesIO()","io.BytesIO(b'x')"),("io.BytesIO()","open('MUST_NOT_EXIST','wb')"),
        ("C(buf,","C('MUST_NOT_EXIST',"),("C(buf,","C(other,"),("C(buf,","C(filename=buf,"),
        ("pagesize=(612,792)","pagesize=[612,792]"),("pagesize=(612,792)","pagesize=(612,793)"),
        ("pagesize=(612,792)","pagesize=(612.0,792)"),("pagesize=(612,792)","pagesize=(+612,792)"),
        ("invariant=1","invariant=True"),("invariant=1","invariant=0"),("invariant=1,",""),
        ("pageCompression=0","pageCompression=False"),("pageCompression=0","pageCompression=1"),
        ("pageCompression=0","pageCompression=0,encrypt='x'"),("pageCompression=0","pageCompression=0,bottomup=0"),
        ("setFont('Helvetica',12)","setFont('Courier',12)"),("setFont('Helvetica',12)","setFont('Helvetica',13)"),
        ("setFont('Helvetica',12)","setFont('Helvetica',12,leading=14)"),
        ("drawString(72,720,","drawString(73,720,"),("drawString(72,720,","drawString(72,719,"),
        ("drawString(72,720,","drawString(72.0,720,"),("drawString(72,720,","drawString(+72,720,"),
        ("'hello'","''"),("'hello'","b'hello'"),("'hello'","'héllo'"),("'hello'","'x\\ny'"),
        ("'hello'","'x(hello)'"),("'hello'","'x\\\\y'"),("'hello'",repr("x"*257)),
        ("drawString(72,720,'hello')","drawString(72,720,'hello',mode=1)"),
        ("c.save()","c.save('MUST_NOT_EXIST')"),("c.save()","c.showPage()"),("c.save()","c.save()\nc.save()"),
        ("buf.getvalue()","other.getvalue()"),("buf.getvalue()","buf.read()"),("buf.getvalue()","buf.getvalue(1)"),
        ("decode('ascii')","decode('utf-8')"),("decode('ascii')","decode()"),("decode('ascii')","decode(encoding='ascii')"),
        ("print(","len("),("decode('ascii'))","decode('ascii'),end='')"),("print(base64","out=print(base64"),
        ("c.setFont","buf.setFont"),("c.drawString","buf.drawString"),("c.save","buf.save"),
        ("c=C(buf,","buf=C(buf,"),("buf=io.BytesIO()","__annotations__=io.BytesIO()"),
    ]:
        assert a in s,a;out.append(s.replace(a,b,1))
    out += [s+"print(buf.getvalue())\n",s+"print(1)\n","print(1)\n"+s,"x=1\n"+s,
            s.replace("c.setFont('Helvetica',12)\n",""),s.replace("c.save()\n",""),
            s.replace("c.drawString(72,720,'hello')\n","c.drawString(72,720,'hello')\nc.drawString(72,720,'hello')\n"),
            "x='hello'\n"+s.replace("'hello'","x"),"def f()->int:\n    return 1\n"+s,
            "import os\n"+s, "import reportlab as r\n"+s, "from reportlab.pdfgen.canvas import Canvas as print\n"+s,
            "from reportlab.pdfgen.canvas import *\n"+s, "from reportlab.pdfgen import Canvas\n"+s,
            "from reportlab.pdfgen.canvas import Canvas as __builtins__\n"+s,
            "print=1\n"+s, "C=1\n"+s, "buf=io.BytesIO()\nc=C(buf)\n",s*17]
    return out
# Reference parser is only used on synthetic safe ReportLab documents and
# native outputs that first pass exact canonical wire verification.
DECODER="""import sys,io,base64,json
from pypdf import PdfReader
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
 print(json.dumps([len(reader.pages),[float(x) for x in page.mediabox],text,runs],ensure_ascii=True,separators=(',',':')))
"""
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
    with tempfile.TemporaryDirectory(prefix="aor-reportlab-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import reportlab,pypdf,PIL,charset_normalizer,sys; assert all(sys.argv[1] in m.__file__ for m in (reportlab,pypdf,PIL,charset_normalizer)); print(reportlab.Version,pypdf.__version__,PIL.__version__,charset_normalizer.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"4.4.10 7.4.2 13.0.0 3.5.3\n"
        dec=folder/"decode.py";dec.write_text(DECODER)
        for start in range(0,len(docs),16):
            batch=docs[start:start+16]
            src.write_text(HEADER+"".join(group(c,start+i) for i,c in enumerate(batch)))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            decoded=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=want.stdout,capture_output=True,timeout=120);require(decoded)
            oracle=[json.loads(line) for line in decoded.stdout.splitlines()]
            assert oracle==[[1,[0.,0.,612.,792.],text,[[text,[1.,0.,0.,1.,0.,0.],[1.,0.,0.,1.,72.,720.],"/Helvetica",12.]]] for text in batch]
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_reportlab" in rust.read_bytes()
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
        for h in HEADER.splitlines()[4:]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_reportlab" not in b.stdout
    print(f"PASS ReportLab: {len(docs)} synthetic PDFs, {runs} actual binaries, {total} validated canonical PDF bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
