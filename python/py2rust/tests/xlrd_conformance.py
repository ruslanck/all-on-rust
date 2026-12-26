"""Pinned xlrd 2.0.1 canonical raw BIFF2 LABEL/INTEGER vs compiled Rust."""
import argparse,hashlib,os,random,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
WHEEL="xlrd-2.0.1-py2.py3-none-any.whl"
SHA="6a33ee89877bd9abc1158129f6e94be74e2679636b8a205b43b85206c3f0bbdd"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import xlrd\nimport xlrd as x\nfrom xlrd import open_workbook as W\n"
ALPHABET=bytes([*range(0x20,0x7f),*range(0xa0,0x100)])
def rec(op,payload):return struct.pack("<HH",op,len(payload))+payload
def make(value):
    prefix=rec(9,struct.pack("<HH",2,0x10))+rec(0x42,struct.pack("<H",1252))
    if type(value) is bytes:
        assert len(value)<=255 and all(c in ALPHABET for c in value)
        cell=rec(4,bytes(7)+bytes([len(value)])+value)
    else:
        assert type(value) is int and 0<=value<=65535
        cell=rec(2,bytes(7)+struct.pack("<H",value))
    return prefix+cell+rec(10,b"")
def cases():
    yield from [b"",b" ",b"foo  bar",ALPHABET,b"\xff"*255,b"A"*255,b"  hello  ",b"=formula is literal",b"\xa0\xad"]
    yield from (bytes([n]) for n in ALPHABET)
    yield from [0,1,2,255,256,32767,32768,65534,65535]
    rng=random.Random(2052026)
    for i in range(320):
        if i%2:yield rng.randrange(65536)
        else:yield bytes(rng.choices(ALPHABET,k=rng.randint(0,255)))
def expr(wire,i=0):
    return ["xlrd.open_workbook","x.open_workbook","W"][i%3]+f"(file_contents={wire!r}).sheet_by_index(0).cell_value(0,0)"
def statement(value,i):
    e=expr(make(value),i)
    if type(value) is bytes:return f"t={e}\nprint(len(t),t,'prefix:'+t)\n"
    return f"n={e}\nprint(n,n+0.5,n=={value}.0)\n"
def rejects():
    wire=make(b"AB");e=expr(wire)
    ctor=f"xlrd.open_workbook(file_contents={wire!r})"
    sheet=ctor+".sheet_by_index(0)"
    out=[ctor,sheet,sheet+".nrows",sheet+".cell_value(0,1)",sheet+".cell_value(1,0)",sheet+".cell_value(True,0)",
         sheet+".cell_value(+0,0)",sheet+".cell_value(0,-0)",sheet+".cell_value(0)",sheet+".cell_value(rowx=0,colx=0)",
         sheet+".cell_value(0,0,1)",sheet+".cell(0,0)",sheet+".cell_value",ctor+".sheet_by_index(1).cell_value(0,0)",
         ctor+".sheet_by_index(True).cell_value(0,0)",ctor+".sheet_by_index(-0).cell_value(0,0)",
         ctor+".sheet_by_index(sheetx=0).cell_value(0,0)",ctor+".sheet_by_name('Sheet1').cell_value(0,0)",
         "xlrd.open_workbook('MUST_NOT_EXIST').sheet_by_index(0).cell_value(0,0)",
         f"xlrd.open_workbook({wire!r}).sheet_by_index(0).cell_value(0,0)",
         e.replace(f"file_contents={wire!r}",f"file_contents={wire!r},on_demand=True"),
         e.replace(f"file_contents={wire!r}",f"file_contents={wire!r},encoding_override='ascii'"),
         e.replace(f"file_contents={wire!r}",f"file_contents={wire!r},formatting_info=True"),
         f"w={wire!r}\n"+e.replace(repr(wire),"w"),f"i=0\n"+e.replace("cell_value(0,0)","cell_value(i,0)"),
         f"b={ctor}\nb.sheet_by_index(0).cell_value(0,0)",f"s={sheet}\ns.cell_value(0,0)",
         "from xlrd import *","from xlrd import Book","import xlrd as print","from xlrd import open_workbook as __builtins__",
         "xlrd=1","x=1","W=1"]
    # Malformed raw fixtures are NEVER executed by the external package.
    # Every byte outside the admitted LABEL data is structural.
    data_at=26
    for j in range(len(wire)):
        if data_at<=j<data_at+2:continue
        w=bytearray(wire);w[j]^=128;out.append(expr(bytes(w)))
    for w in [b"",wire[:4],wire[:14],wire[:-1],wire+b"\x00",wire+b"A"*256,
              b"PK\x03\x04"+wire,bytes.fromhex("d0cf11e0a1b11ae1")+wire,
              make(b"A").replace(b"A",b"\x1f",1),make(b"A").replace(b"A",b"\x7f",1),make(b"A").replace(b"A",b"\x80",1),
              make(b"A").replace(b"A",b"\x9f",1),
              wire[:14]+rec(6,bytes(9))+wire[-4:],wire[:14]+rec(3,bytes(15))+wire[-4:],
              wire[:14]+rec(4,bytes(7)+b"\x00")+rec(4,bytes(7)+b"\x00")+wire[-4:],
              wire[:8]+wire[14:],wire[:14]+rec(2,bytes(8))+wire[-4:],wire[:14]+rec(2,bytes(10))+wire[-4:]]:
        out.append(expr(w))
    # Also mutate numeric record framing, excluding its two arbitrary value bytes.
    num=make(12345)
    for j in range(len(num)):
        if 25<=j<27:continue
        w=bytearray(num);w[j]^=128;out.append(expr(bytes(w)))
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
    with tempfile.TemporaryDirectory(prefix="aor-xlrd-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,"-S","-c","import xlrd,importlib.metadata as m,sys; assert sys.argv[1] in xlrd.__file__; print(m.version('xlrd'))",wheel],folder,refenv);require(probe);assert probe.stdout==b"2.0.1\n"
        for start in range(0,len(docs),24):
            src.write_text(HEADER+"".join(statement(c,start+i) for i,c in enumerate(docs[start:start+24])))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_xlrd" in rust.read_bytes()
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
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_xlrd" not in b.stdout
    print(f"PASS xlrd: {len(docs)} synthetic BIFF2 worksheets, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 3 inert imports")
if __name__=="__main__":main()
