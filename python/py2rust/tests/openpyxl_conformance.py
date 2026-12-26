"""Pinned openpyxl one-cell semantic XLSX generation vs native Rust ZIP+OOXML."""
import argparse,base64,hashlib,io,json,os,random,shutil,struct,subprocess,sys,tempfile,zlib
from pathlib import Path
from zipfile import ZipFile
PINS={
 "openpyxl-3.1.5-py2.py3-none-any.whl":"5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2",
 "et_xmlfile-2.0.0-py3-none-any.whl":"7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import io\nfrom io import BytesIO as B\nimport base64\nfrom base64 import b64encode as E\nfrom openpyxl import Workbook as W\nimport openpyxl as x\nimport openpyxl\n"
ALPHABET="".join(chr(i) for i in list(range(32,127))+list(range(160,256))+list(range(0x400,0x500)))
ERRORS=("#NULL!","#DIV/0!","#VALUE!","#REF!","#NAME?","#NUM!","#N/A")
# Independent exact canonical byte witness; Python struct and CRC standard library
# are only used in tests, not in emitted Rust.
PARTS={
'[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
'_rels/.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
'xl/workbook.xml':'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet" sheetId="1" r:id="rId1"/></sheets></workbook>',
'xl/_rels/workbook.xml.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'}
def canonical(value):
    if type(value) is str:
        assert 1<=len(value)<=256 and not value.startswith("=") and value not in ERRORS and all(c in ALPHABET for c in value)
        text=value.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        cell=f'<c r="A1" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'
    else:
        assert type(value) is int and abs(value)<=999999999999999
        cell=f'<c r="A1" t="n"><v>{value}</v></c>'
    sheet='<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="A1:A1"/><sheetData><row r="1">'+cell+'</row></sheetData></worksheet>'
    parts={**PARTS,'xl/worksheets/sheet1.xml':sheet}
    body=bytearray();cd=bytearray()
    for name,text in parts.items():
        name=name.encode("ascii");data=text.encode("utf-8");size=len(data);crc=zlib.crc32(data);offset=len(body)
        body+=struct.pack("<I5H3I2H",0x04034b50,20,0,0,0,33,crc,size,size,len(name),0)+name+data
        cd+=struct.pack("<I6H3I5H2I",0x02014b50,20,20,0,0,0,33,crc,size,size,len(name),0,0,0,0,0,offset)+name
    return bytes(body+cd+struct.pack("<I4H2IH",0x06054b50,0,0,5,5,len(cd),len(body),0))
def cases():
    yield from ["hello", " ", "   ", " x  y ", " & < > ' \" ", "Русский текст Ё ё", "Café \xa0 Ö", "_x0041_ _x000A_ _x005F_", "A=1", "#N/A ", " "+ALPHABET[:255]," "*256,"&"*256,"<"*256,"Я"*256,0,1,-1,999999999999999,-999999999999999,10**14,-10**14,900719925474099]
    yield from [c for c in ALPHABET if c!="="]
    rng=random.Random(2032026)
    for _ in range(218):yield "a"+"".join(rng.choices(ALPHABET,k=rng.randint(0,255)))
    for _ in range(74):yield rng.randint(-999999999999999,999999999999999)
def group(value,i=0):
    w,b=("w","b") if i%2==0 else ("wb2","buf2")
    ctor,buf,enc=[("W","io.BytesIO","base64.b64encode"),("x.Workbook","B","E"),("openpyxl.Workbook","B","E")][i%3]
    expr=repr(value)
    if type(value) is int and i%3==0:expr=hex(value)
    if type(value) is int and value>=0 and i%3==1:expr="+"+str(value)
    return (f"{w}={ctor}()\n{w}.active['A1']={expr}\n{b}={buf}()\n"
            f"{w}.save({b})\nprint({enc}({b}.getvalue()).decode('ascii'))\n")
def rejects():
    s=group("hello");out=[]
    for a,b in [
        ("W()","W(write_only=True)"),("W()","W(1)"),("W()","W(iso_dates=True)"),
        ("active['A1']","active['A2']"),("active['A1']","active['a1']"),("active['A1']","active[1]"),
        ("active['A1']","active['A1:B2']"),("active['A1']","active['A1'].value"),("w.active","w.worksheet"),
        ("w.active","other.active"),("'hello'","''"),("'hello'","b'hello'"),
        ("'hello'","'=1+1'"),("'hello'","'='"),("'hello'","'#N/A'"),("'hello'","'#DIV/0!'"),
        ("'hello'","'\\x00'"),("'hello'","'x\\ny'"),("'hello'","'\\x7f'"),("'hello'","'\\x80'"),
        ("'hello'","'Ā'"),("'hello'","'😀'"),("'hello'","'\\ud800'"),("'hello'",repr("Я"*257)),
        ("'hello'","True"),("'hello'","None"),("'hello'","1.0"),("'hello'","1000000000000000"),
        ("'hello'","-1000000000000000"),("'hello'","--1"),("'hello'","1+2"),("'hello'","'a'*2"),
        ("io.BytesIO()","io.BytesIO(b'x')"),("io.BytesIO()","open('MUST_NOT_EXIST','wb')"),
        ("b=io.BytesIO()","w=io.BytesIO()"),("w.save(b)","w.save('MUST_NOT_EXIST')"),
        ("w.save(b)","w.save(other)"),("w.save(b)","w.save(filename=b)"),("w.save","other.save"),
        ("b.getvalue()","other.getvalue()"),("b.getvalue()","b.read()"),("b.getvalue()","b.getvalue(1)"),
        ("decode('ascii')","decode('utf-8')"),("decode('ascii')","decode()"),("decode('ascii')","decode(encoding='ascii')"),
        ("print(","len("),("decode('ascii'))","decode('ascii'),end='')"),("print(base64","out=print(base64"),
        ("w=W","W=W"),("w=W","print=W"),("w=W","__annotations__=W")
    ]:
        assert a in s,a;out.append(s.replace(a,b,1))
    out += [s+"print(w.active['A1'].value)\n",s+"print(1)\n","print(1)\n"+s,"x=1\n"+s,
            s.replace("w.active['A1']='hello'\n",""),s.replace("w.save(b)\n",""),
            s.replace("w.active['A1']='hello'\n","w.active['A1']='hello'\nw.active['A1']=1\n"),
            "x='hello'\n"+s.replace("'hello'","x"),"def f2()->int:\n    return 1\n"+s,
            "import os\n"+s,"from openpyxl import Workbook as print\n"+s,
            "from openpyxl import *\n"+s,"from openpyxl import Workbook as __builtins__\n"+s,
            "from openpyxl import load_workbook\n"+s,"print=1\n"+s,"W=1\n"+s,"w=W()\n",s*17]
    return out
# Only safe generated reference XLSX and preverified exact canonical native XLSX
# reach this independent openpyxl reader. Never load arbitrary files/archives.
DECODER="""import sys,io,base64,json,zipfile
from openpyxl import load_workbook
for line in sys.stdin.buffer:
 wire=base64.b64decode(line.strip(),validate=True)
 with zipfile.ZipFile(io.BytesIO(wire)) as z:
  assert not z.testzip()
 book=load_workbook(io.BytesIO(wire),read_only=False,data_only=False,keep_links=False)
 s=book.active;c=s['A1']
 assert not book._external_links and not book.vba_archive
 print(json.dumps([book.sheetnames,s.title,s.calculate_dimension(),s.max_row,s.max_column,c.value,c.data_type],ensure_ascii=True,separators=(',',':')))
"""
def expected(value):
    return [["Sheet"],"Sheet","A1:A1",1,1,value,"s" if type(value) is str else "n"]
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
    with tempfile.TemporaryDirectory(prefix="aor-openpyxl-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import openpyxl,et_xmlfile,sys; assert all(sys.argv[1] in m.__file__ for m in (openpyxl,et_xmlfile)); print(openpyxl.__version__,et_xmlfile.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"3.1.5 2.0.0\n"
        dec=folder/"decode.py";dec.write_text(DECODER)
        for start in range(0,len(docs),16):
            batch=docs[start:start+16]
            src.write_text(HEADER+"".join(group(c,start+i) for i,c in enumerate(batch)),encoding="utf-8")
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            decoded=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=want.stdout,capture_output=True,timeout=120);require(decoded)
            oracle=[json.loads(line) for line in decoded.stdout.splitlines()]
            assert oracle==[expected(value) for value in batch],(batch,oracle)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_openpyxl" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout.endswith(b"\n")
                lines=got.stdout.splitlines();assert len(lines)==len(batch)
                for line,value in zip(lines,batch):
                    wire=base64.b64decode(line,validate=True)
                    assert base64.b64encode(wire)==line and wire==canonical(value)
                    sha.update(wire);total+=len(wire)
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
        for h in HEADER.splitlines()[4:]+["from openpyxl import Workbook"]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_openpyxl" not in b.stdout
    print(f"PASS openpyxl: {len(docs)} synthetic XLSX, {runs} actual binaries, {total} validated canonical XLSX bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
