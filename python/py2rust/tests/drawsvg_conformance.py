"""Pinned drawsvg 2.5.1 one-rectangle Drawing serialization vs compiled Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
WHEEL="drawsvg-2.5.1-py3-none-any.whl"
SHA="0792ffe1946e6f0d5aba1c2c90ac51cbc1a4a352a9a46b3fc56751197e6fc4e9"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import drawsvg\nimport drawsvg as draw\nfrom drawsvg import Drawing as D, Rectangle as R\n"
def cases():
    rng=random.Random(1942026)
    for w,h in [(1,1),(1,256),(256,1),(256,256),(2,3),(10,9)]:
        for color in ("#000000","#FFFFFF","#12aBcF"):
            yield w,h,0,0,w,h,color
            yield w,h,w-1,h-1,1,1,color
            if w>1:yield w,h,1,0,w-1,h,color
            if h>1:yield w,h,0,1,w,h-1,color
    for _ in range(520):
        w,h=rng.randint(1,256),rng.randint(1,256);x,y=rng.randrange(w),rng.randrange(h)
        rw,rh=rng.randint(1,w-x),rng.randint(1,h-y)
        yield w,h,x,y,rw,rh,f"#{rng.randrange(1<<24):06x}"
def statements(case,i):
    w,h,x,y,rw,rh,fill=case
    ctor,rect=[("drawsvg.Drawing","draw.Rectangle"),("draw.Drawing","R"),("D","drawsvg.Rectangle")][i%3]
    # Each iteration rebinds a new Drawing, preserves old alias/snapshot, then
    # a second view shares the new rectangle and repeat serialization.
    return (f"a={ctor}({w},{h})\nb=a\nb.append({rect}({x},{y},{rw},{rh},fill={fill!r}))\n"
            f"s=a.as_svg()\nprint(s)\nprint(b.as_svg()==s,len(s))\n"
            f"a={ctor}(1,1)\na.append({rect}(0,0,1,1,fill='#000000'))\nprint(a.as_svg())\nprint(b.as_svg()==s)\n")
def rejects():
    e="R(0,0,1,1,fill='#123456')";head="a=D(2,2)\n"
    return [
        "D()","D(0,1)","D(1,257)","D(True,1)","D(+1,1)","D(-1,1)","D(1.0,1)","D(width=1,height=1)","D(1,1,origin='center')",
        "x=2\nD(x,1)",e,head+"a.append("+e+",1)",head+"a.append()",head+"a.append(1)",head+"a.append(element="+e+")",
        head+"a.append(R(0,0,1,1))",head+"a.append(R(0,0,1,1,fill='red'))",
        head+"a.append(R(0,0,1,1,fill='#12345'))",head+"a.append(R(0,0,1,1,fill='#12345g'))",
        head+"a.append(R(0,0,1,1,fill='url(file:///MUST_NOT_EXIST)'))",
        head+"a.append(R(0,0,1,1,fill='#123456',stroke='#000000'))",
        head+"a.append(R(0,0,1,1,style='fill:red'))",head+"a.append(R(0,0,1,1,fill='#123456',id='x'))",
        head+"a.append(R(-1,0,1,1,fill='#123456'))",head+"a.append(R(+0,0,1,1,fill='#123456'))",
        head+"a.append(R(True,0,1,1,fill='#123456'))",head+"a.append(R(0,0,0,1,fill='#123456'))",
        head+"a.append(R(0,0,257,1,fill='#123456'))",head+"a.append(R(256,0,1,1,fill='#123456'))",
        head+"x=0\na.append(R(x,0,1,1,fill='#123456'))",head+"col='#123456'\na.append(R(0,0,1,1,fill=col))",
        head+"a.as_svg('MUST_NOT_EXIST')",head+"a.as_svg(output_file='MUST_NOT_EXIST')",head+"a.save_svg('MUST_NOT_EXIST')",
        head+"a.save_png('MUST_NOT_EXIST')",head+"a.elements",head+"a.elements=[]",head+"print(a)",head+"str(a)",head+"len(a)",
        head+"bool(a)",head+"a==a",head+"a is a",head+"a[0]",head+"x="+e+"\na.append(x)",
        "D(1,1).as_svg()", "D(1,1).append("+e+")",
        "from drawsvg import *","from drawsvg import Circle","import drawsvg as print","from drawsvg import Drawing as __builtins__",
        "drawsvg=1","draw=1","D=1","R=1","__annotations__=D(1,1)",
    ]
def runtime_cases():
    # Narrow subset failures, not Python exception parity. Reference permits
    # empty/multiple/overflowing geometry, so these are Rust-only probes.
    e="R(0,0,1,1,fill='#123456')"
    return [
        ("a=D(2,2)\nprint(a.as_svg())",b"drawsvg requires one rectangle before as_svg"),
        ("a=D(2,2)\nb=a\nb.append("+e+")\na.append("+e+")",b"drawsvg permits exactly one rectangle per drawing"),
        ("a=D(1,1)\na.append(R(1,0,1,1,fill='#123456'))",b"drawsvg rectangle outside restricted drawing bounds"),
        ("a=D(1,1)\na.append(R(0,1,1,1,fill='#123456'))",b"drawsvg rectangle outside restricted drawing bounds"),
        ("a=D(2,2)\na.append(R(0,0,3,1,fill='#123456'))",b"drawsvg rectangle outside restricted drawing bounds"),
        ("a=D(2,2)\na.append(R(0,0,1,3,fill='#123456'))",b"drawsvg rectangle outside restricted drawing bounds"),
    ]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheel=a.reference.resolve();assert wheel.name==WHEEL and hashlib.sha256(wheel.read_bytes()).hexdigest()==SHA
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=reject_count=runtime_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-drawsvg-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,"-S","-c","import drawsvg,importlib.metadata as m,sys; assert sys.argv[1] in drawsvg.__file__; print(m.version('drawsvg'))",wheel],folder,refenv);require(probe);assert probe.stdout==b"2.5.1\n"
        for start in range(0,len(docs),24):
            src.write_text(HEADER+"".join(statements(c,start+i) for i,c in enumerate(docs[start:start+24])))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_drawsvg" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==want.stdout and not got.stderr,(start,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt,error in runtime_cases():
            src.write_text(HEADER+stmt+"\n")
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""})
                assert got.returncode==1 and not got.stdout and got.stderr.rstrip().endswith(error),(stmt,got.stdout,got.stderr)
                runtime_count+=1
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
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_drawsvg" not in b.stdout
    print(f"PASS drawsvg: {len(docs)} synthetic drawings, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {runtime_count} restricted-state binaries, {reject_count} atomic rejects, 3 inert imports")
if __name__=="__main__":main()
