"""Pinned python-docx one-paragraph text/semantic DOCX vs compiled native OPC."""
import argparse,base64,hashlib,io,json,os,random,shutil,struct,subprocess,sys,tempfile,zlib
from pathlib import Path
from zipfile import ZipFile
PINS={
 "python_docx-1.2.0-py3-none-any.whl":"3fd478f3250fbbbfd3b94fe1e985955737c145627498896a8a6bf81f4baf66c7",
 "lxml-6.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl":"54a7f95e4de5fb94e2f9f4b9055c6ba33bf3d628fd77a1d647c5923caa2cdcdc",
 "typing_extensions-4.16.0-py3-none-any.whl":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import io\nfrom io import BytesIO as B\nimport base64\nfrom base64 import b64encode as E\nfrom docx import Document as D\nimport docx as x\nimport docx\n"
def valid(c):
    n=ord(c);return 32<=n<=126 or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff
# Independently assemble exact bounded OPC ZIP witness with Python struct/CRC.
PARTS={
'[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
'_rels/.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'}
SECTION='<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1800" w:bottom="1440" w:left="1800" w:header="720" w:footer="720" w:gutter="0"/><w:cols w:space="720"/><w:docGrid w:linePitch="360"/></w:sectPr>'
def canonical(text):
    assert isinstance(text,str) and len(text)<=256 and all(map(valid,text))
    if text:
        escaped=text.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        para=f'<w:p><w:r><w:t xml:space="preserve">{escaped}</w:t></w:r></w:p>'
    else:para='<w:p/>'
    doc='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+para+SECTION+'</w:body></w:document>'
    parts={**PARTS,'word/document.xml':doc}
    body=bytearray();cd=bytearray()
    for name,value in parts.items():
        name=name.encode("ascii");data=value.encode("utf-8");size=len(data);crc=zlib.crc32(data);offset=len(body)
        body+=struct.pack("<I5H3I2H",0x04034b50,20,0,0,0,33,crc,size,size,len(name),0)+name+data
        cd+=struct.pack("<I6H3I5H2I",0x02014b50,20,20,0,0,0,33,crc,size,size,len(name),0,0,0,0,0,offset)+name
    return bytes(body+cd+struct.pack("<I4H2IH",0x06054b50,0,0,3,3,len(cd),len(body),0))
def cases():
    yield from [""," ","   "," x  y "," & < > ' \" ","Русский текст Ё ё","Café \xa0 Ö","漢字 العربية हिन्दी😀","\u2028\u2029","_x0041_ _x000A_ _x005F_","<w:hyperlink> & </w:hyperlink>"," "*256,"&"*256,"<"*256,"\U0010ffff"*256,"a"*256]
    yield from (chr(n) for n in range(32,127))
    yield from (chr(n) for n in range(0xa0,0x100))
    yield from (chr(n) for n in [0x100,0x17f,0x300,0x400,0x4ff,0xd7ff,0xe000,0xfdd0,0xfdef,0xfffd,0x10000,0x1fffe,0x1ffff,0x10fffe,0x10ffff,0xfeff,0x200b,0x2066,0x202f,0x200d])
    rng=random.Random(2072026)
    def scalar():
        while True:
            c=chr(rng.randrange(0x110000))
            if valid(c):return c
    for _ in range(296):yield "".join(scalar() for _ in range(rng.randint(0,256)))
def group(text,i=0):
    d,p,b=("d","p","b") if i%2==0 else ("doc2","para2","buf2")
    ctor,buf,enc=[("D","io.BytesIO","base64.b64encode"),("x.Document","B","E"),("docx.Document","B","E")][i%3]
    return (f"{d}={ctor}()\n{p}={d}.add_paragraph({text!r})\nprint({p}.text)\n{b}={buf}()\n"
            f"{d}.save({b})\nprint({enc}({b}.getvalue()).decode('ascii'))\n")
def rejects():
    s=group("hello");out=[]
    for a,b in [
        ("D()","D('MUST_NOT_EXIST')"),("D()","D(None)"),("D()","D(docx=None)"),
        ("add_paragraph('hello')","add_paragraph()"),("add_paragraph('hello')","add_paragraph(text='hello')"),
        ("add_paragraph('hello')","add_paragraph('hello',style='Normal')"),("d.add_paragraph","other.add_paragraph"),
        ("'hello'","b'hello'"),("'hello'","True"),("'hello'","None"),("'hello'","1"),("'hello'","'a'*2"),
        ("'hello'","'\\x00'"),("'hello'","'\\t'"),("'hello'","'\\n'"),("'hello'","'\\r'"),
        ("'hello'","'\\x1f'"),("'hello'","'\\x7f'"),("'hello'","'\\x80'"),("'hello'","'\\x9f'"),
        ("'hello'","'\\ud800'"),("'hello'","'\\ufffe'"),("'hello'","'\\uffff'"),("'hello'",repr("😀"*257)),
        ("print(p.text)","print(d.text)"),("print(p.text)","print(p.runs)"),("print(p.text)","print(p.text,end='')"),
        ("print(p.text)","print(str(p.text))"),("print(p.text)","x=p.text"),
        ("io.BytesIO()","io.BytesIO(b'x')"),("io.BytesIO()","open('MUST_NOT_EXIST','wb')"),
        ("b=io.BytesIO()","d=io.BytesIO()"),("b=io.BytesIO()","p=io.BytesIO()"),
        ("p=d.add_paragraph","d=d.add_paragraph"),("d.save(b)","d.save('MUST_NOT_EXIST')"),
        ("d.save(b)","d.save(other)"),("d.save(b)","d.save(path_or_stream=b)"),("d.save","other.save"),
        ("b.getvalue()","other.getvalue()"),("b.getvalue()","b.read()"),("b.getvalue()","b.getvalue(1)"),
        ("decode('ascii')","decode('utf-8')"),("decode('ascii')","decode()"),("decode('ascii')","decode(encoding='ascii')"),
        ("print(base64","len(base64"),("decode('ascii'))","decode('ascii'),end='')"),("print(base64","out=print(base64"),
        ("d=D","D=D"),("d=D","print=D"),("d=D","__annotations__=D")
    ]:
        assert a in s,a;out.append(s.replace(a,b,1))
    out += [s+"print(p.text)\n",s+"print(1)\n","print(1)\n"+s,"x=1\n"+s,
            s.replace("print(p.text)\n",""),s.replace("d.save(b)\n",""),
            s.replace("p=d.add_paragraph('hello')\n","p=d.add_paragraph('hello')\np.add_run('x')\n"),
            "i='hello'\n"+s.replace("'hello'","i"),"def f2()->int:\n    return 1\n"+s,
            "import os\n"+s,"from docx import Document as print\n"+s,
            "from docx import *\n"+s,"from docx import Document as __builtins__\n"+s,
            "from docx import shared\n"+s,"print=1\n"+s,"D=1\n"+s,"d=D()\n",s*17]
    return out
# Only safe generated reference DOCX and preverified exact canonical native DOCX
# reach pinned python-docx. Decode output frames by literal LF only.
DECODER="""import sys,io,base64,json,zipfile
from docx import Document
for line in sys.stdin.buffer:
 wire=base64.b64decode(line.strip(),validate=True)
 with zipfile.ZipFile(io.BytesIO(wire)) as z:
  assert not z.testzip()
 d=Document(io.BytesIO(wire));p=d.paragraphs[0];sec=d.sections[0]
 print(json.dumps([len(d.paragraphs),len(d.tables),p.text,[r.text for r in p.runs],len(d.sections),[int(getattr(sec,k)) for k in ('page_width','page_height','top_margin','right_margin','bottom_margin','left_margin','header_distance','footer_distance','gutter')]],ensure_ascii=True,separators=(',',':')))
"""
def expected(text):
    return [1,0,text,[text] if text else [],1,[7772400,10058400,914400,1143000,914400,1143000,457200,457200,0]]
def frames(out,batch):
    lines=out.split(b"\n")
    assert lines[-1]==b"" and len(lines)==2*len(batch)+1,(len(lines),len(batch))
    for i,text in enumerate(batch):assert lines[2*i]==text.encode("utf-8")
    return lines[1:-1:2]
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
    with tempfile.TemporaryDirectory(prefix="aor-docx-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import docx,lxml,typing_extensions,sys,importlib.metadata; assert all(sys.argv[1] in m.__file__ for m in (docx,lxml,typing_extensions)); print(docx.__version__,lxml.__version__,importlib.metadata.version('typing-extensions'))",deps],folder,refenv);require(probe);assert probe.stdout==b"1.2.0 6.1.1 4.16.0\n"
        dec=folder/"decode.py";dec.write_text(DECODER)
        for start in range(0,len(docs),16):
            batch=docs[start:start+16]
            src.write_text(HEADER+"".join(group(c,start+i) for i,c in enumerate(batch)),encoding="utf-8")
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            ref_lines=frames(want.stdout,batch)
            decoded=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=b"\n".join(ref_lines)+b"\n",capture_output=True,timeout=120);require(decoded)
            oracle=[json.loads(line) for line in decoded.stdout.splitlines()]
            assert oracle==[expected(text) for text in batch],(batch,oracle)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_docx" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout.endswith(b"\n")
                lines=frames(got.stdout,batch)
                for line,text in zip(lines,batch):
                    wire=base64.b64decode(line,validate=True)
                    assert base64.b64encode(wire)==line and wire==canonical(text)
                    sha.update(wire);total+=len(wire)
                observed=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=b"\n".join(lines)+b"\n",capture_output=True,timeout=120);require(observed);assert observed.stdout==decoded.stdout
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
        for h in HEADER.splitlines()[4:]+["from docx import Document"]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_docx" not in b.stdout
    print(f"PASS docx: {len(docs)} synthetic DOCX, {runs} actual binaries, {total} validated canonical DOCX bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
