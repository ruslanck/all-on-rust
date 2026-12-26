"""Pinned Pillow 13.0.0 uniform RGB pixel tuple comparison with compiled Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
WHEEL="pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
SHA="42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca"
ROOT=Path(__file__).resolve().parents[1]
HEADER="from PIL import Image\nfrom PIL import Image as I\nimport PIL.Image as J\nimport PIL.Image\n"
def sources():
    rng=random.Random(1852026)
    cases=[(w,h,r,g,b,x,y) for w,h in [(1,1),(1,256),(256,1),(256,256),(13,19)] for r,g,b in [(0,0,0),(255,255,255),(0,255,1),(254,1,128)] for x,y in sorted({(0,0),(w-1,h-1)})]
    for _ in range(640):
        w,h=rng.randint(1,256),rng.randint(1,256)
        cases.append((w,h,*[rng.randrange(256) for _ in range(3)],rng.randrange(w),rng.randrange(h)))
    for i,(w,h,r,g,b,x,y) in enumerate(cases):
        target=["Image","I","J","PIL.Image"][i%4]
        yield f"p={target}.new('RGB', ({w},{h}), ({r},{g},{b})).getpixel(({x},{y}))\nq=p\nprint(q,len(q),bool(q),str(q),q[0],q[1],q[-1],q[-3])\n"
def rejects():
    good="Image.new('RGB',(2,3),(4,5,6))"
    return [
        good,good+".save('MUST_NOT_EXIST')",good+".getpixel((2,0))",good+".getpixel((0,3))",
        good+".getpixel((-1,0))",good+".getpixel((True,0))",good+".getpixel((+0,0))",
        good+".getpixel([0,0])",good+".getpixel((0,))",good+".getpixel(xy=(0,0))",
        good+".getpixel((0,0),1)",good+".getpixel()",good+".getpixel((0,0)).foo",
        good+".getpixel((0,0)) == (4,5,6)",good+".getpixel((0,0)) == "+good+".getpixel((0,0))",
        "x=0\n"+good+".getpixel((x,0))","im="+good+"\nim.getpixel((0,0))",
        "Image.new('L',(2,3),0).getpixel((0,0))","Image.new('RGBA',(2,3),(1,2,3,4)).getpixel((0,0))",
        "Image.new('RGB',(0,1),(0,0,0)).getpixel((0,0))","Image.new('RGB',(257,1),(0,0,0)).getpixel((0,0))",
        "Image.new('RGB',(True,1),(0,0,0)).getpixel((0,0))","Image.new('RGB',(1,1),(0,256,0)).getpixel((0,0))",
        "Image.new('RGB',(1,1),(0,-1,0)).getpixel((0,0))","Image.new('RGB',(1,1),(False,0,0)).getpixel((0,0))",
        "Image.new('RGB',[1,1],(0,0,0)).getpixel((0,0))","Image.new('RGB',(1,1),[0,0,0]).getpixel((0,0))",
        "Image.new('RGB',(1,1),'red').getpixel((0,0))","Image.new('RGB',(1,1),0).getpixel((0,0))",
        "Image.new('RGB',(1,1)).getpixel((0,0))","Image.new(mode='RGB',size=(1,1),color=(0,0,0)).getpixel((0,0))",
        "Image.open('MUST_NOT_EXIST')","from PIL.Image import new","from PIL import ImageDraw","from PIL import *",
        "import PIL","import PIL.Image as print","from PIL import Image as __annotations__",
        "Image=1","I=1","J=1","PIL=1","__annotations__="+good+".getpixel((0,0))",
    ]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheel=a.reference.resolve();assert wheel.name==WHEEL and hashlib.sha256(wheel.read_bytes()).hexdigest()==SHA
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    cases=list(sources());runs=total=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-pillow-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        with ZipFile(wheel) as z:
            for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
            z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import PIL,sys; assert sys.argv[1] in PIL.__file__; print(PIL.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"13.0.0\n"
        for start in range(0,len(cases),48):
            src.write_text(HEADER+"".join(cases[start:start+48]))
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_pillow" in rust.read_bytes()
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
                assert got.returncode and not got.stdout and b"Traceback" not in got.stderr,(stmt,mode,got.stdout,got.stderr)
                if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
                else:assert not rust.exists()
                assert not (folder/"MUST_NOT_EXIST").exists()
                reject_count+=1
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for h in HEADER.splitlines():
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_pillow" not in b.stdout
    print(f"PASS Pillow: {len(cases)} synthetic RGB pixels, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
