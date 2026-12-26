"""Pinned CairoSVG/Cairo and Pillow vs Rust-generated PNG, pixel semantics only."""
import argparse,base64,binascii,hashlib,io,os,random,shutil,struct,subprocess,sys,tempfile,zlib
from pathlib import Path
from zipfile import ZipFile
PINS={
 "cairocffi-1.7.1-py3-none-any.whl":"9803a0e11f6c962f3b0ae2ec8ba6ae45e957a146a004697a1ac1bbf16b073b3f",
 "cairosvg-2.9.1-py3-none-any.whl":"f91c5628e834be024a0ed4544d76261cd84016a4c73bcdf26c386495825c05a1",
 "cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl":"c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf",
 "cssselect2-0.10.1-py3-none-any.whl":"25cc4494d55985d6a6da359be48da6ce98c28dcbafa2314c383ace3fc32ec868",
 "defusedxml-0.7.1-py2.py3-none-any.whl":"a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61",
 "pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":"42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
 "pycparser-3.0-py3-none-any.whl":"b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992",
 "tinycss2-1.5.1-py3-none-any.whl":"3415ba0f5839c062696996998176c4a3751d18b7edaaeeb658c9ce21ec150661",
 "webencodings-0.6.1-py3-none-any.whl":"7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b"}
CAIRO=Path("/lib/x86_64-linux-gnu/libcairo.so.2")
CAIRO_SHA="55e6961d9c35923426aca75b85e10d69977428ffb6569719be13a87eb4fcab66"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import cairosvg\nimport cairosvg as c\nfrom cairosvg import svg2png as S\nimport base64\nimport base64 as b\nfrom base64 import b64encode as E\n"
def make(w,h,x,y,rw,rh,color):
    assert 1<=w<=256 and 1<=h<=256 and 0<=x<w and 0<=y<h and 1<=rw<=w-x and 1<=rh<=h-y
    assert len(color)==6 and all(c in "0123456789abcdefABCDEF" for c in color)
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}"><rect x="{x}" y="{y}" width="{rw}" height="{rh}" fill="#{color}"/></svg>'.encode("ascii")
def cases():
    rng=random.Random(1912026)
    for w,h in [(1,1),(1,256),(256,1),(256,256),(3,2),(64,17),(17,64)]:
        for color in ("000000","FFFFFF","12aBcF","00ff00"):
            yield make(w,h,0,0,w,h,color)
            if w>1:yield make(w,h,1,0,w-1,h,color)
            if h>1:yield make(w,h,0,1,w,h-1,color)
    for _ in range(260):
        w,h=rng.randint(1,63),rng.randint(1,67);x,y=rng.randrange(w),rng.randrange(h)
        rw,rh=rng.randint(1,w-x),rng.randint(1,h-y)
        yield make(w,h,x,y,rw,rh,f"{rng.randrange(1<<24):06x}")
def expr(s,i=0):
    enc,svg=[("base64.b64encode","cairosvg.svg2png"),("b.b64encode","c.svg2png"),("E","S")][i%3]
    return f"{enc}({svg}(bytestring={s!r})).decode('ascii')"
def statement(s,i=0):return "print("+expr(s,i)+")"
def rejects():
    s=make(3,2,1,0,2,2,"12ABCF");e=expr(s)
    out=[e, "x="+e, "print(len("+e+"))", "print("+e+" == 'x')", "print("+e+",'')",
       "print("+e+",end='')",f"print(cairosvg.svg2png(bytestring={s!r}))",
       f"print(base64.b64encode(cairosvg.svg2png(bytestring={s!r})))",
       statement(s).replace("decode('ascii')","decode('utf-8')"),statement(s).replace("decode('ascii')","decode()"),
       statement(s).replace("decode('ascii')","decode(encoding='ascii')"),
       statement(s).replace(f"bytestring={s!r}",repr(s)),statement(s).replace(f"bytestring={s!r}","url='MUST_NOT_EXIST'"),
       statement(s).replace(f"bytestring={s!r}",f"bytestring={s!r},write_to='MUST_NOT_EXIST'"),
       statement(s).replace(f"bytestring={s!r}",f"bytestring={s!r},unsafe=True"),
       statement(s).replace(f"bytestring={s!r}",f"bytestring={s!r},scale=1"),
       statement(s).replace(f"bytestring={s!r}",f"bytestring={s.decode()!r}"),
       f"x={s!r}\n"+statement(s).replace(repr(s),"x"),
       "from cairosvg import svg2pdf","from cairosvg import *","import cairosvg as print",
       "from cairosvg import svg2png as __builtins__", "cairosvg=1","S=1","b=1","E=1","print=1\n"+statement(s)]
    for old,new in [
        (b'width="3"',b'width="03"'),(b'width="3"',b'width="0"'),(b'width="3"',b'width="257"'),
        (b'height="2"',b'height="0"'),(b'height="2"',b'height="257"'),(b'x="1"',b'x="-1"'),
        (b'x="1"',b'x="2"'),(b'y="0"',b'y="1"'),(b'width="2"',b'width="0"'),
        (b'width="2"',b'width="3"'),(b'fill="#12ABCF"',b'fill="#abc"'),(b'fill="#12ABCF"',b'fill="#12ABCG"'),
        (b'fill="#12ABCF"',b'fill="red"'),(b'fill="#12ABCF"',b'fill="url(file:///MUST_NOT_EXIST)"'),
        (b'fill="#12ABCF"',b'fill="#12ABCF" opacity="0.5"'),(b'<rect',b'<rect transform="translate(0)"'),
        (b'<rect',b'<image href="file:///MUST_NOT_EXIST"'),(b'<rect',b'<rect style="fill: red"'),
        (b'xmlns="http://www.w3.org/2000/svg"',b'xmlns="https://invalid.invalid/"'),
        (b'<svg ',b'<svg  '),(b'<svg ',b'<SVG '),(b'width="3"',b'width="3px"'),
        (b'></svg>',b'></svg>\n'),(b'</svg>',b'<rect/></svg>'),(b'</svg>',b'<script>bad</script></svg>'),
        (b'<svg ',b'<?xml version="1.0"?><svg '),(b'<svg ',b'<!DOCTYPE svg SYSTEM "file:///MUST_NOT_EXIST"><svg '),
        (b'<svg ',b'<!--hello--><svg '),(b'<svg ',b'\xef\xbb\xbf<svg '),(b'12ABCF',b'12&#65;BCF'),
        (b'width="3"',b'width="3.0"'),(b'x="1"',b'x="+1"'),(b'x="1"',b'x=" 1"'),
    ]:out.append(statement(s.replace(old,new)))
    out.extend(statement(x) for x in (b"",s[:-1],s+b"\n",s+b"X"*256,s.replace(b'"',b"'")))
    return out
def png_pixels(line):
    # Independent strict PNG layout verifier. Native output is expected to use
    # these three chunks and filter0; Cairo output is decoded via pinned Pillow.
    png=base64.b64decode(line,validate=True)
    assert base64.b64encode(png)==line and png[:8]==b"\x89PNG\r\n\x1a\n"
    at=8;chunks=[]
    while at<len(png):
        assert len(png)-at>=12
        n=struct.unpack_from(">I",png,at)[0];assert n<=len(png)-at-12
        kind=png[at+4:at+8];body=png[at+8:at+8+n]
        assert binascii.crc32(kind+body)&0xffffffff==struct.unpack_from(">I",png,at+8+n)[0]
        chunks.append((kind,body));at+=n+12
    assert [k for k,_ in chunks]==[b"IHDR",b"IDAT",b"IEND"] and chunks[2][1]==b""
    w,h,depth,color,compression,filt,interlace=struct.unpack(">IIBBBBB",chunks[0][1])
    assert 1<=w<=256 and 1<=h<=256 and (depth,compression,filt,interlace)==(8,0,0,0) and color in (2,6)
    ch=3 if color==2 else 4;stride=w*ch+1
    obj=zlib.decompressobj();raw=obj.decompress(chunks[1][1],h*stride+1)+obj.flush()
    assert obj.eof and not obj.unused_data and not obj.unconsumed_tail and len(raw)==h*stride
    assert all(raw[i]==0 for i in range(0,len(raw),stride))
    pixels=b"".join(raw[i+1:i+stride] for i in range(0,len(raw),stride))
    return w,h,"RGB" if color==2 else "RGBA",pixels
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheels=[a.reference.resolve()/n for n in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    assert hashlib.sha256(CAIRO.read_bytes()).hexdigest()==CAIRO_SHA,CAIRO
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-cairosvg-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for wheel in wheels:
            with ZipFile(wheel) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import cairosvg,cairocffi,PIL,sys; assert sys.argv[1] in cairosvg.__file__ and sys.argv[1] in PIL.__file__; print(cairosvg.__version__,cairocffi.cairo_version_string(),PIL.__version__)",deps],folder,refenv);require(probe);assert probe.stdout==b"2.9.1 1.18.4 13.0.0\n"
        # Decode reference output with pinned Pillow (separate process, no
        # arbitrary malformed input; PNGs made by safe synthetic templates).
        decoder=folder/"decode.py"
        decoder.write_text("import sys,io,base64\nfrom PIL import Image\nfor line in sys.stdin.buffer:\n im=Image.open(io.BytesIO(base64.b64decode(line.strip(),validate=True)))\n print(im.width,im.height,im.mode,base64.b64encode(im.tobytes()).decode('ascii'))\n")
        for start in range(0,len(docs),16):
            src.write_text(HEADER+"\n".join(statement(c,start+i) for i,c in enumerate(docs[start:start+16]))+"\n")
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr,want.stderr
            decoded=subprocess.run([sys.executable,"-S",str(decoder)],cwd=folder,env=refenv,input=want.stdout,capture_output=True,timeout=120);require(decoded)
            oracle=[]
            for line in decoded.stdout.splitlines():
                w,h,mode,pix=line.split();oracle.append((int(w),int(h),mode.decode(),base64.b64decode(pix,validate=True)))
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_cairosvg" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout.endswith(b"\n")
                sample=[png_pixels(line) for line in got.stdout.splitlines()]
                assert sample==oracle,(start,flags,[(w,h,m,len(p)) for w,h,m,p in sample],[(w,h,m,len(p)) for w,h,m,p in oracle])
                # Also decode actual Rust-generated PNGs with pinned Pillow.
                observed=subprocess.run([sys.executable,"-S",str(decoder)],cwd=folder,env=refenv,input=got.stdout,capture_output=True,timeout=120);require(observed);assert observed.stdout==decoded.stdout
                runs+=1
                for w,h,m,p in sample: sha.update(struct.pack(">HH",w,h)+m.encode()+p);total+=len(p)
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
        for h in HEADER.splitlines()[:3]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_cairosvg" not in b.stdout
    print(f"PASS CairoSVG: {len(docs)} synthetic SVGs, {runs} actual binaries, {total} exact pixel bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 3 inert imports")
if __name__=="__main__":main()
