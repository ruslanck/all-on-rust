"""Pinned tifffile/NumPy, synthetic canonical grayscale8 TIFF vs compiled Rust."""
import argparse,hashlib,os,random,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "tifffile-2026.12.12-py3-none-any.whl":"3330e1fcafb4ac7f00f0519195fde10943bd2f35615b6ef3985a79e6ddbb5fb2",
 "numpy-2.4.4-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":"81f4a14bee47aec54f883e0cad2d73986640c1590eb9bfaaba7ad17394481e6e"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import tifffile\nimport tifffile as t\nfrom tifffile import imread as R\nimport io\nfrom io import BytesIO as B\nimport io as i\n"
def make(w,h,endian,pixels):
    assert endian in ("<",">") and 1<=w<=256 and 1<=h<=256 and len(pixels)==w*h
    tags=[(256,4,w),(257,4,h),(258,3,8),(259,3,1),(262,3,1),(273,4,134),(277,3,1),(278,4,h),(279,4,w*h),(284,3,1)]
    return ((b"II" if endian=="<" else b"MM")+struct.pack(endian+"HIH",42,8,10)
            +b"".join(struct.pack(endian+"HHI",tag,k,1)+(struct.pack(endian+"H",v)+b"\x00\x00" if k==3 else struct.pack(endian+"I",v)) for tag,k,v in tags)
            +b"\0"*4+pixels)
def expr(wire,i=0):
    return ["tifffile.imread(io.BytesIO(","t.imread(i.BytesIO(","R(B("][i%3]+repr(wire)+"))"
def cases():
    rng=random.Random(1882026)
    for endian in ("<",">"):
        for w,h in [(1,1),(1,256),(256,1),(256,256),(2,3),(8,9),(31,17)]:
            yield w,h,make(w,h,endian,bytes((i*73+11)%256 for i in range(w*h)))
        for _ in range(125):
            w,h=rng.randint(1,23),rng.randint(1,25)
            yield w,h,make(w,h,endian,rng.randbytes(w*h))
def statements(case,i):
    w,h,wire=case;e=expr(wire,i)
    # Large wire tests exercise bounded maximum without multiplying source size.
    if w*h>4096:return f"print(int({e}[-1,-1]),{e}.shape[-1])\n"
    return (f"print({e}.shape[0],{e}.shape[-1],str({e}.dtype),int({e}[0,0]),int({e}[-1,-1]),"
            f"int({e}[{h//2},{w//2}]),int({e}[{-h},{-w}]))\n")
def rejects():
    wire=make(3,2,"<",b"abcdef");e=expr(wire)
    out=[e,e+".shape",e+".dtype",e+"[0,0]",f"int({e}[2,0])",f"int({e}[0,3])",f"int({e}[-3,0])",f"int({e}[0,-4])",
         f"int({e}[True,0])",f"int({e}[0])",f"int({e}[0,0,0])",f"str({e})",e+".shape[2]",e+".shape[-3]",e+".shape[True]",e+".shape[1:]",
         "tifffile.imread('MUST_NOT_EXIST').shape[0]","tifffile.imread(b'abc').shape[0]",
         f"tifffile.imread(io.BytesIO({wire!r}),key=0).shape[0]",f"tifffile.imread(io.BytesIO({wire!r}),plugin='other').shape[0]",
         f"tifffile.imread(io.BytesIO(initial_bytes={wire!r})).shape[0]",
         f"x={wire!r}\ntifffile.imread(io.BytesIO(x)).shape[0]",
         f"x=io.BytesIO({wire!r})\ntifffile.imread(x).shape[0]",
         f"x={e}\nprint(x.shape[0])",f"x=0\nint({e}[x,0])",f"x=0\n{e}.shape[x]",
         "import tifffile as print","from tifffile import imread as __builtins__","from tifffile import TiffFile","from tifffile import *",
         "tifffile=1","R=1","t=1","B=1","io=1","i=1",f"str=1\nstr({e}.dtype)",f"int=1\nint({e}[0,0])"]
    # Every byte in the canonical header/IFD is structural except pad/offset
    # etc which are also fixed by this grammar. Mutate each to prove refusal;
    # width/height mutations cannot retain matching row/count/length.
    for j in range(134):
        w=bytearray(wire);w[j]^=0x80;out.append(expr(bytes(w))+".shape[0]")
    for w in [b"",wire[:1],wire[:8],wire[:133],wire[:-1],wire+b"\x00",wire+b"\x00"*65536]:
        out.append(expr(w)+".shape[0]")
    return out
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
    with tempfile.TemporaryDirectory(prefix="aor-tifffile-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import tifffile,numpy,sys; assert sys.argv[1] in tifffile.__file__ and sys.argv[1] in numpy.__file__; print(tifffile.__version__,numpy.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"2026.12.12 2.4.4\n"
        for start in range(0,len(docs),16):
            src.write_text(HEADER+"".join(statements(c,i+start) for i,c in enumerate(docs[start:start+16])))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_tifffile" in rust.read_bytes()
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
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_tifffile" not in b.stdout
    print(f"PASS tifffile: {len(docs)} synthetic TIFFs, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 6 inert imports")
if __name__=="__main__":main()
