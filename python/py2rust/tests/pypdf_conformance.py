"""Pinned pypdf 7.4.2 canonical synthetic one-page text PDF vs compiled Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
WHEEL="pypdf-7.4.2-py3-none-any.whl"
SHA="50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import pypdf\nimport pypdf as p\nfrom pypdf import PdfReader as R\nimport io\nimport io as i\nfrom io import BytesIO as B\n"
PDF_HEADER = b"%PDF-1.4\n"
OBJECTS = (
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
    b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
)
CONTENT_START=b"BT\n/F1 12 Tf\n72 720 Td\n("
CONTENT_END=b") Tj\nET\n"
ALPHABET=bytes(n for n in range(32,127) if n not in b"()\\")
def make(text):
    assert isinstance(text,bytes) and 1<=len(text)<=256 and all(c in ALPHABET for c in text)
    pdf=bytearray(PDF_HEADER);offsets=[]
    stream=CONTENT_START+text+CONTENT_END
    last=b"5 0 obj\n<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"endstream\nendobj\n"
    for obj in (*OBJECTS,last):
        offsets.append(len(pdf));pdf+=obj
    xref=len(pdf)
    pdf+=b"xref\n0 6\n0000000000 65535 f \n"
    for off in offsets:pdf+=f"{off:010d} 00000 n \n".encode()
    pdf+=b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(xref).encode()+b"\n%%EOF\n"
    return bytes(pdf)
def cases():
    yield from [b"Hello, world!", b" ", b" "*256, b"  start end  ",b"foo   bar",ALPHABET,ALPHABET*2,b"X"*256,b"%EOF /JavaScript /OpenAction are plain text here"]
    yield from (bytes([n]) for n in ALPHABET)
    rng=random.Random(1982026)
    for _ in range(240):
        yield bytes(rng.choices(ALPHABET,k=rng.randint(1,256)))
def expr(wire,i=0):
    return ["pypdf.PdfReader(io.BytesIO(","p.PdfReader(i.BytesIO(","R(B("][i%3]+repr(wire)+"))"
def statements(text,i):
    e=expr(make(text),i)
    return (f"s={e}.pages[0].extract_text()\nprint(len({e}.pages),len(s),s)\n"
            f"print({e}.pages[-1].extract_text()==s,{e}.pages[+0].extract_text()==s,{e}.pages[-0].extract_text()==s)\n")
def rejects():
    wire=make(b"abc");e=expr(wire)
    out=[e,e+".pages",e+".pages[0]",e+".pages[0].extract_text(1)",e+".pages[0].extract_text(extraction_mode='layout')",
         e+".pages[0].extract_text",e+".pages[0].mediabox",e+".pages[1].extract_text()",e+".pages[-2].extract_text()",
         e+".pages[True].extract_text()",e+".pages[0.0].extract_text()",e+".pages[0:1].extract_text()",
         f"x=0\n{e}.pages[x].extract_text()",f"len({e}.pages[0])",f"x={e}\nprint(len(x.pages))",
         "pypdf.PdfReader('MUST_NOT_EXIST').pages[0].extract_text()",f"pypdf.PdfReader(io.BytesIO({wire!r}),strict=True).pages[0].extract_text()",
         f"pypdf.PdfReader(stream=io.BytesIO({wire!r})).pages[0].extract_text()",
         f"pypdf.PdfReader(io.BytesIO(initial_bytes={wire!r})).pages[0].extract_text()",
         f"x={wire!r}\npypdf.PdfReader(io.BytesIO(x)).pages[0].extract_text()",
         f"x=io.BytesIO({wire!r})\npypdf.PdfReader(x).pages[0].extract_text()",
         f"x={wire!r}\nlen(pypdf.PdfReader(io.BytesIO(x)).pages)",
         "from pypdf import PdfWriter","from pypdf import *","import pypdf as print","from pypdf import PdfReader as __builtins__",
         "pypdf=1","p=1","R=1","B=1",f"len=1\nlen({e}.pages)"]
    # Malformed PDF fixtures NEVER executed by pypdf. Corrupt structure,
    # including IFD-like xref, stream length, fixed font and trailer bytes.
    for old,new in [
        (b"%PDF-1.4",b"%PDF-1.7"),(b"%PDF-1.4",b"%PDF-2.0"),(b"1 0 obj",b"1 1 obj"),(b"/Count 1",b"/Count 2"),
        (b"/Kids [3 0 R]",b"/Kids [3 0 R 3 0 R]"),(b"/Parent 2 0 R",b"/Parent 1 0 R"),
        (b"/MediaBox [0 0 612 792]",b"/MediaBox [0 0 600 792]"),(b"/BaseFont /Helvetica",b"/BaseFont /Courier"),
        (b"/Encoding /WinAnsiEncoding",b"/Encoding /Identity-H"),(b"/Type1",b"/Type0"),
        (b"/Length 35",b"/Length 34"),(b"/Length 35",b"/Length 035"),(b"/Length 35",b"/Length 999999999"),
        (b"/Length 35",b"/Length 0 /Filter /FlateDecode"),(b"72 720 Td",b"73 720 Td"),
        (b"/F1 12 Tf",b"/F1 13 Tf"),(b"(abc) Tj",b"(a\\bc) Tj"),(b"(abc) Tj",b"(a(b)c) Tj"),
        (b"(abc) Tj",b"(a\x00c) Tj"),(b"(abc) Tj",b"(a\x80c) Tj"),(b"(abc) Tj",b"() Tj"),
        (b"(abc) Tj",b"("+b"x"*257+b") Tj"),(b"(abc) Tj",b"<616263> Tj"),
        (b"\nET\n",b"\n(abc) Tj\nET\n"),(b"endstream\n",b"endstream \n"),
        (b"xref\n0 6",b"xref\n0 5"),(b"0000000009 00000 n ",b"0000000010 00000 n "),
        (b"0000000038",b"0000000039"), # dropped below if absent
        (b"65535 f ",b"65534 f "),(b"/Size 6",b"/Size 7"),(b"/Root 1 0 R",b"/Root 2 0 R"),
        (b"/Root 1 0 R",b"/Root 1 0 R /Encrypt 6 0 R"),(b"/Pages 2 0 R",b"/Pages 2 0 R /OpenAction 6 0 R"),
        (b"startxref\n422",b"startxref\n421"),(b"%%EOF\n",b"%%EOF\r\n"),
    ]:
        if old in wire:out.append(expr(wire.replace(old,new,1))+".pages[0].extract_text()")
    # Randomly mutate structural bytes with a high bit (never valid canonical).
    rng=random.Random(1982027);start=wire.index(CONTENT_START)+len(CONTENT_START)
    structural=[j for j in range(len(wire)) if not start<=j<start+3]
    for j in rng.sample(structural,96):
        w=bytearray(wire);w[j]^=128;out.append(f"len({expr(bytes(w))}.pages)")
    for w in (b"",wire[:8],wire[:338],wire[:-1],wire+b"\n",wire+b"x"*1024):
        out.append(expr(w)+".pages[0].extract_text()")
    return out
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheel=a.reference.resolve();assert wheel.name==WHEEL and hashlib.sha256(wheel.read_bytes()).hexdigest()==SHA
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-pypdf-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,"-S","-c","import pypdf,importlib.metadata as m,sys; assert sys.argv[1] in pypdf.__file__; print(m.version('pypdf'))",wheel],folder,refenv);require(probe);assert probe.stdout==b"7.4.2\n"
        for start in range(0,len(docs),24):
            src.write_text(HEADER+"".join(statements(c,start+i) for i,c in enumerate(docs[start:start+24])))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_pypdf" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==want.stdout and not got.stderr,(start,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt in rejects():
            src.write_text(HEADER+stmt+"\n")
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
        for h in HEADER.splitlines():
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_pypdf" not in b.stdout
    print(f"PASS pypdf: {len(docs)} synthetic PDFs, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 6 inert imports")
if __name__=="__main__":main()
