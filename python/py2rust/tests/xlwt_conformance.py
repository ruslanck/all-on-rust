"""Pinned xlwt semantic BIFF8 generation vs compiled native CFB."""
import argparse,base64,hashlib,io,json,os,random,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "xlwt-1.3.0-py2.py3-none-any.whl":"a082260524678ba48a297d922cc385f58278b8aa68741596a87de01a9c628b2e",
 "xlrd-2.0.1-py2.py3-none-any.whl":"6a33ee89877bd9abc1158129f6e94be74e2679636b8a205b43b85206c3f0bbdd"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import io\nfrom io import BytesIO as B\nimport base64\nfrom base64 import b64encode as E\nfrom xlwt import Workbook as W\nimport xlwt as x\nimport xlwt\n"
# Exact independent field assembly of canonical native wire. No reference artifact
# is copied; this test assembles CFB headers, directory, FAT and records with struct.
p=lambda fmt,*v:struct.pack('<'+fmt,*v)
rec=lambda id,data=b'':p('HH',id,len(data))+data
def bof(t):return rec(0x0809,p('HHHHII',0x600,t,0x0dbb,1997,0x00000041,0x00000006))
def a16(id,v=0):return rec(id,p('H',v))
def cfb(data):
 data=data.ljust(4096,b'\0');h=bytearray(512)
 h[:8]=bytes.fromhex('d0cf11e0a1b11ae1');struct.pack_into('<5H',h,24,0x3e,3,0xfffe,9,6)
 struct.pack_into('<9I',h,40,0,1,0,0,4096,0xfffffffe,0,0xfffffffe,0)
 struct.pack_into('<109I',h,76,9,*([0xffffffff]*108))
 def entry(name,kind,child,start,size):
  x=bytearray(128);n=(name+'\0').encode('utf-16le');x[:len(n)]=n
  struct.pack_into('<HBBIII',x,64,len(n),kind,1,0xffffffff,0xffffffff,child)
  struct.pack_into('<IQ',x,116,start,size);return x
 d=entry("Root Entry",5,1,0xfffffffe,0)+entry("Workbook",2,0xffffffff,1,4096)+bytes(256)
 fat=p('128I',0xfffffffe,*range(2,9),0xfffffffe,0xfffffffd,*([0xffffffff]*118))
 return bytes(h)+d+data+fat
def biff(n):
 # fixed classic BIFF8 font and XF table constructed from fields.
 font=p('5H4B',200,0,0x7fff,400,0,0,0,0,0)+p('BB',5,0)+b'Arial'
 def xf(style):
  return p('HHHBBBBIIH',0,0,0xfff5 if style else 1,0x20,0,0,0,0,0,0x20c0)
 glob=bof(5)+a16(0xe1,1200)+a16(0xc1)+rec(0xe2)+rec(0x5c,b'\0\0\0'+b' '*109)+a16(0x42,1200)+a16(0x161)+a16(0x13d,1)+a16(0x19)+a16(0x12)+a16(0x13)+a16(0x1af)+a16(0x1bc)
 glob+=rec(0x3d,p('9H',0,0,16000,9000,0x38,0,0,1,600))+a16(0x40)+a16(0x8d)+a16(0x22)+a16(0x0e,1)+a16(0x1b7)+a16(0xda)
 glob+=rec(0x31,font)+b''.join(rec(0xe0,xf(i<15)) for i in range(16))+rec(0x293,p('HBB',0x8000,0,0xff))+a16(0x160)
 bs=lambda offset:rec(0x85,p('IBBBB',offset,0,0,6,0)+b'Sheet1')
 glob+=bs(len(glob)+len(bs(0))+4)+rec(0x0a)
 sheet=bof(0x10)+a16(0xd,1)+a16(0xc,100)+a16(0xf,1)+a16(0x11)+rec(0x10,p('d',0.001))+a16(0x5f,1)
 sheet+=rec(0x80,p('4H',0,0,0,0))+rec(0x225,p('2H',0,300))+a16(0x81)
 sheet+=rec(0x200,p('IIHHH',0,1,0,1,0))+rec(0x208,p('6HI',0,0,1,300,0,0,0x100))
 sheet+=rec(0x203,p('HHHd',0,0,15,n))+rec(0x23e,p('HHHIHHI',0x6b6,0,0,0x40,0,100,0))+rec(0x0a)
 return glob+sheet
def canonical(value):
    assert type(value) is int and abs(value)<=999999999999999
    return cfb(biff(value))
def cases():
    yield from [0,1,-1,999999999999999,-999999999999999,10**14,-10**14,900719925474099,32767,32768,-32768,-32769,2**30,-2**30,2**31,-2**31]
    yield from range(-128,129)
    rng=random.Random(2062026)
    for _ in range(260):yield rng.randint(-999999999999999,999999999999999)
def group(value,i=0):
    w,s,b=("w","sh","b") if i%2==0 else ("wb2","sheet2","buf2")
    ctor,buf,enc=[("W","io.BytesIO","base64.b64encode"),("x.Workbook","B","E"),("xlwt.Workbook","B","E")][i%3]
    expr=repr(value)
    if i%3==0:expr=hex(value)
    if value>=0 and i%3==1:expr="+"+str(value)
    return (f"{w}={ctor}()\n{s}={w}.add_sheet('Sheet1')\n{s}.write(0,0,{expr})\n{b}={buf}()\n"
            f"{w}.save({b})\nprint({enc}({b}.getvalue()).decode('ascii'))\n")
def rejects():
    s=group(123,2);s=s.replace("wb2","w").replace("sheet2","sh").replace("buf2","b").replace("xlwt.Workbook","W").replace("B()","io.BytesIO()").replace("E(","base64.b64encode(")
    assert "write(0,0,123)" in s
    out=[]
    for a,b in [
        ("W()","W(encoding='ascii')"),("W()","W(1)"),("W()","W(style_compression=2)"),
        ("add_sheet('Sheet1')","add_sheet('other')"),("add_sheet('Sheet1')","add_sheet(name='Sheet1')"),
        ("add_sheet('Sheet1')","add_sheet('Sheet1',cell_overwrite_ok=True)"),("w.add_sheet","other.add_sheet"),
        ("sh.write","other.write"),("write(0,0,","write(1,0,"),("write(0,0,","write(0,1,"),
        ("write(0,0,","write(False,0,"),("write(0,0,","write(0,0.0,"),("write(0,0,","write(+0,0,"),
        ("write(0,0,123)","write(r=0,c=0,label=123)"),("write(0,0,123)","write(0,0,123,style=1)"),
        ("123)","'123')"),("123)","b'123')"),("123)","True)"),("123)","None)"),("123)","1.5)"),
        ("123)","1000000000000000)"),("123)","-1000000000000000)"),("123)","--1)"),("123)","1+2)"),
        ("123)","xlwt.Formula('1+1'))"),("123)","float('nan'))"),("123)","1e4)"),("123)","other)"),
        ("io.BytesIO()","io.BytesIO(b'x')"),("io.BytesIO()","open('MUST_NOT_EXIST','wb')"),
        ("b=io.BytesIO()","w=io.BytesIO()"),("b=io.BytesIO()","sh=io.BytesIO()"),
        ("sh=w.add_sheet","w=w.add_sheet"),("w.save(b)","w.save('MUST_NOT_EXIST')"),
        ("w.save(b)","w.save(other)"),("w.save(b)","w.save(filename=b)"),("w.save","other.save"),
        ("b.getvalue()","other.getvalue()"),("b.getvalue()","b.read()"),("b.getvalue()","b.getvalue(1)"),
        ("decode('ascii')","decode('utf-8')"),("decode('ascii')","decode()"),("decode('ascii')","decode(encoding='ascii')"),
        ("print(","len("),("decode('ascii'))","decode('ascii'),end='')"),("print(base64","out=print(base64"),
        ("w=W","W=W"),("w=W","print=W"),("w=W","__annotations__=W")
    ]:
        assert a in s,a;out.append(s.replace(a,b,1))
    out += [s+"print(w)\n",s+"print(1)\n","print(1)\n"+s,"x=1\n"+s,
            s.replace("sh.write(0,0,123)\n",""),s.replace("w.save(b)\n",""),
            s.replace("sh.write(0,0,123)\n","sh.write(0,0,123)\nsh.write(0,1,1)\n"),
            "i=123\n"+s.replace("123)","i)"),"def f2()->int:\n    return 1\n"+s,
            "import os\n"+s,"from xlwt import Workbook as print\n"+s,
            "from xlwt import *\n"+s,"from xlwt import Workbook as __builtins__\n"+s,
            "from xlwt import Formula\n"+s,"print=1\n"+s,"W=1\n"+s,"w=W()\n",s*17]
    return out
# Only safe generated reference XLS and preverified exact canonical native XLS
# reach pinned xlrd. No arbitrary files/archives or execution.
DECODER="""import sys,base64,json
import xlrd
for line in sys.stdin.buffer:
 wire=base64.b64decode(line.strip(),validate=True)
 results=[]
 for fmt in (False,True):
  book=xlrd.open_workbook(file_contents=wire,formatting_info=fmt)
  s=book.sheet_by_index(0)
  results.append([book.biff_version,book.sheet_names(),book.nsheets,s.name,s.nrows,s.ncols,s.cell_type(0,0),s.cell_value(0,0)])
 assert results[0]==results[1]
 print(json.dumps(results[0],ensure_ascii=True,separators=(',',':')))
"""
def expected(value):
    return [80,["Sheet1"],1,"Sheet1",1,1,2,float(value)]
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
    with tempfile.TemporaryDirectory(prefix="aor-xlwt-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import xlwt,xlrd,sys; assert all(sys.argv[1] in m.__file__ for m in (xlwt,xlrd)); print(xlwt.__VERSION__,xlrd.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"1.3.0 2.0.1\n"
        dec=folder/"decode.py";dec.write_text(DECODER)
        for start in range(0,len(docs),16):
            batch=docs[start:start+16]
            src.write_text(HEADER+"".join(group(c,start+i) for i,c in enumerate(batch)),encoding="utf-8")
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            decoded=subprocess.run([sys.executable,"-S",str(dec)],cwd=folder,env=refenv,input=want.stdout,capture_output=True,timeout=120);require(decoded)
            oracle=[json.loads(line) for line in decoded.stdout.splitlines()]
            assert oracle==[expected(value) for value in batch],(batch,oracle)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_xlwt" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout.endswith(b"\n")
                lines=got.stdout.splitlines();assert len(lines)==len(batch)
                for line,value in zip(lines,batch):
                    wire=base64.b64decode(line,validate=True)
                    assert base64.b64encode(wire)==line and len(wire)==5632 and wire==canonical(value)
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
        for h in HEADER.splitlines()[4:]+["from xlwt import Workbook"]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_xlwt" not in b.stdout
    print(f"PASS xlwt: {len(docs)} synthetic XLS, {runs} actual binaries, {total} validated canonical XLS bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
