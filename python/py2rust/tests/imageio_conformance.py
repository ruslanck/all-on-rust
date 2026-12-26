"""Pinned ImageIO/Pillow/NumPy RGB8 PNG bounded projections vs native Rust."""
import argparse,binascii,hashlib,os,random,shutil,struct,subprocess,sys,tempfile,zipfile,zlib
from pathlib import Path
PINS={"imageio":"d71174e7af8369a4f73525c5b1c0d2621eb2827ed3cfd7327560be02ac1b4084",
      "pillow":"42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
      "numpy":"704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import imageio\nimport imageio as im\nimport imageio.v3 as v\nfrom imageio import v3 as q\nfrom imageio.v3 import imread as R\n"
SIG=b"\x89PNG\r\n\x1a\n"
def chunk(kind,body):
    return struct.pack(">I",len(body))+kind+body+struct.pack(">I",binascii.crc32(kind+body)&0xffffffff)
def ihdr(w,h,depth=8,color=2,comp=0,filter_method=0,interlace=0):
    return chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,depth,color,comp,filter_method,interlace))
def make_png(w,h,payload,split=None,head=None):
    if split is None:parts=[payload]
    elif split==1022:parts=[b'']*510+[payload[:1],payload[1:]]+[b'']*510
    else:parts=[payload[i:i+split] for i in range(0,len(payload),split)]
    return SIG+(ihdr(w,h) if head is None else head)+b''.join(chunk(b'IDAT',p)for p in parts)+chunk(b'IEND',b'')
def paeth(a,b,c):
    p=a+b-c;ds=(abs(p-a),abs(p-b),abs(p-c))
    return (a,b,c)[ds.index(min(ds))]
def raw_rows(w,h,pix,filters):
    s=w*3;out=bytearray()
    for y in range(h):
        f=filters[y%len(filters)];out.append(f)
        for x in range(s):
            i=y*s+x;a=pix[i-3] if x>=3 else 0;b=pix[i-s] if y else 0;c=pix[i-s-3] if y and x>=3 else 0
            pred=(0,a,b,(a+b)//2,paeth(a,b,c))[f]
            out.append((pix[i]-pred)&255)
    return bytes(out)
def compression(raw,mode):
    if mode==0:return zlib.compress(raw,0)
    if mode==1:
        co=zlib.compressobj(5,zlib.DEFLATED,15,8,zlib.Z_FIXED);return co.compress(raw)+co.flush()
    return zlib.compress(raw,9)
def fixtures():
    rng=random.Random(1862026)
    for i in range(180):
        w,h=rng.randrange(1,11),rng.randrange(1,9)
        pix=bytes(rng.randrange(256) for _ in range(w*h*3))
        filters=[i%5] if i%2 else [rng.randrange(5)for _ in range(h)]
        raw=raw_rows(w,h,pix,filters);p=compression(raw,i%3)
        yield w,h,make_png(w,h,p,split=(rng.randrange(1,16) if i%3==0 else None))
    for w,h in [(1,1),(256,1),(1,256),(256,256),(64,128),(13,19)]:
        pix=bytes([0,31,255])*(w*h)
        for f in range(5):
            p=compression(raw_rows(w,h,pix,[f]),2)
            yield w,h,make_png(w,h,p,split=1022 if w==h==1 else None)
def fixture(rows,offset=0):
    names=["imageio.v3.imread","im.v3.imread","v.imread","q.imread","R"]
    out=[HEADER]
    for i,(w,h,png) in enumerate(rows):
        f=names[(i+offset)%len(names)]
        kwargs="extension='.png',plugin='pillow'" if i%2 else "plugin='pillow',extension='.png'"
        call=f"{f}({png!r},{kwargs})"
        out.append(f"print({call}.shape[0],{call}.shape[-2],{call}.shape[+2],str({call}.dtype))")
        coords=[(0,0,0),(h-1,w-1,2),(-1,-1,-2),(h//2,w//2,1)]
        if w*h<5 and len(png)<1000:coords.extend((y,x,c) for y in range(h) for x in range(w) for c in range(3))
        out.extend(f"print(int({call}[{y},{x},{c}]))" for y,x,c in coords)
    return '\n'.join(out)+'\n'
def malformed():
    p=zlib.compress(b'\0\x01\x02\x03')
    ok=make_png(1,1,p)
    bad=[b'',SIG,ok[:7],ok[:-1],ok+b'\0',b'X'+ok[1:],ok[:30]+bytes([ok[30]^1])+ok[31:]]
    bad += [make_png(w,h,p) for w,h in [(0,1),(1,0),(257,1),(1,257),(2**32-1,1),(1,2**32-1)]]
    bad += [make_png(1,1,p,head=ihdr(1,1,**kw)) for kw in [{"depth":1},{"depth":16},{"color":0},{"color":3},{"color":4},{"color":6},{"comp":1},{"filter_method":1},{"interlace":1}]]
    bad += [SIG+chunk(b'IHDR',b'\0'*12)+chunk(b'IDAT',p)+chunk(b'IEND',b''),
            SIG+chunk(b'IDAT',p)+ihdr(1,1)+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+ihdr(1,1)+chunk(b'IDAT',p)+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+chunk(b'IDAT',b'')+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+chunk(b'IDAT',p),
            SIG+ihdr(1,1)+chunk(b'IDAT',p)+chunk(b'IEND',b'X'),
            SIG+ihdr(1,1)+chunk(b'tEXt',b'A\0B')+chunk(b'IDAT',p)+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+chunk(b'IDAT',p[:1])+chunk(b'tEXt',b'')+chunk(b'IDAT',p[1:])+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+chunk(b'IDAT',p)+chunk(b'IDAT',b'')*1022+chunk(b'IEND',b''),
            SIG+ihdr(1,1)+chunk(b'IDAT',b'X'*1048576)+chunk(b'IEND',b'')]
    return bad
def static_rejects():
    out=[f"R({p!r},extension='.png',plugin='pillow').shape[0]" for p in malformed()]
    good=make_png(1,1,zlib.compress(b'\0\x01\x02\x03'));p=repr(good)
    call=f"R({p},extension='.png',plugin='pillow')"
    out += [call,call+'.shape',call+'.dtype',call+'[0,0,0]',
            f"int({call}[0,0])",f"int({call}[0,0,3])",f"int({call}[-2,0,0])",
            f"int({call}[True,0,0])",f"int({call}[0,0,:])",f"int({call}[(0,0,0,0)])",
            f"{call}.shape[3]",f"{call}.shape[-4]",f"{call}.shape[True]",f"{call}.shape[:]",
            f"i=0\n{call}.shape[i]",f"i=0\nint({call}[i,0,0])",
            f"x={p}\nR(x,extension='.png',plugin='pillow').shape[0]",
            f"R({p},extension='.png').shape[0]",f"R({p},plugin='pillow').shape[0]",
            f"R({p},extension='.jpg',plugin='pillow').shape[0]",f"R({p},extension='.png',plugin='PNG-PIL').shape[0]",
            f"R({p},extension='.png',plugin='pillow',index=0).shape[0]",
            f"R({p},'.png','pillow').shape[0]",f"R({p},extension='.png',plugin='pillow',**{{}}).shape[0]",
            "R('MUST_NOT_EXIST',extension='.png',plugin='pillow').shape[0]",
            "R(open('MUST_NOT_EXIST','w'),extension='.png',plugin='pillow').shape[0]",
            f"imageio.imread({p},extension='.png',plugin='pillow').shape[0]",
            "from imageio import imread", "from imageio.v3 import imwrite","import imageio as str",
            "from imageio.v3 import imread as __builtins__","R=1","q=1","v=1","im=1","imageio=1",
            f"__builtins__=1\nstr({call}.dtype)", f"__builtins__=1\nint({call}[0,0,0])",
            f"def f(str:int)->str:\n    return str({call}.dtype)\nprint(f(1))",
            ]
    return out
def runtime_rejects():
    raw=b'\0\x01\x02\x03';p=zlib.compress(raw)
    bad=[(p[:-1]+bytes([p[-1]^1]),"Adler32"), (p[:1]+bytes([p[1]^1])+p[2:], "FCHECK"),
         (p[:-4]+b'\0'+p[-4:],"extra bytes"), (zlib.compress(raw[:-1]),"scanline length"),
         (zlib.compress(raw+b'\0'),"scanline length"),(zlib.compress(b'\x05'+raw[1:]),"scanline filter"),
         (b'X',"truncated zlib"),(zlib.compress(b'X'*4194305),"decompressed output")]
    return [(make_png(1,1,data),why)for data,why in bad]
def pin_extract(wheels,target):
    for name,p in wheels.items():
        assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[name]
        with zipfile.ZipFile(p)as z:
            for n in z.namelist():
                if n.endswith('/'):continue
                q=Path(n);assert not q.is_absolute() and '..' not in q.parts
                z.extract(n,target)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--pillow',type=Path,required=True)
    ap.add_argument('--numpy',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    all_docs=list(fixtures());total=runs=atomic=n_errors=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-imageio-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';pin_extract({"imageio":args.reference.resolve(),"pillow":args.pillow.resolve(),"numpy":args.numpy.resolve()},ref)
        refenv=env|{"PYTHONPATH":str(ref)}
        probe=run([sys.executable,'-S','-c',"import imageio,PIL,PIL._imaging,numpy,numpy._core._multiarray_umath,sys; print(imageio.__version__,PIL.__version__,numpy.__version__); assert all(sys.argv[1] in m.__file__ for m in (imageio,PIL,PIL._imaging,numpy,numpy._core._multiarray_umath))",ref],folder,refenv);require(probe);assert probe.stdout==b'2.38.2 13.0.0 2.5.5\n'
        for i in range(0,len(all_docs),12):
            src.write_text(fixture(all_docs[i:i+12],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            code=rust.read_bytes();assert all(b'mod '+m in code for m in (b'py_png_decode',b'py_imageio',b'py_zlib',b'py_gzip'))
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for png,why in runtime_rejects():
            src.write_text(HEADER+f"print(R({png!r},extension='.png',plugin='pillow').shape[0])\n")
            require(run([sys.executable,converter,src,'-o',rust],folder));src.unlink()
            for flags in ([],['-O']):
                require(run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder))
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode==1 and not got.stdout and b'imageio.v3.imread:' in got.stderr and why.encode() in got.stderr and b':6:' in got.stderr,(why,got)
                n_errors+=1
        for stmt in static_rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomic+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_imageio' not in b.stdout
    print(f'PASS imageio: {len(all_docs)} reference PNGs, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {n_errors} native malformed stream errors, {atomic} atomic rejects, 5 inert imports')
if __name__=='__main__':main()
