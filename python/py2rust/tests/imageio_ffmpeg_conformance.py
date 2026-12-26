"""Pinned imageio-ffmpeg reference on synthetic RIFF BGR24 vs native bounded reader."""
import argparse,hashlib,os,random,shutil,struct,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN="4749aa8d7c46c0c194373e97d0dba0b8cee66cd1c4fcea84a91ac37d46f79dc1"
FFPIN="0d709a0bed1a43f24cd2c420878c63afea4580671b6949ad19ed124572f3bc3d"
FFNAME="ffmpeg-linux-x86_64-v9.0.2"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import imageio_ffmpeg\nimport imageio_ffmpeg as F\nfrom imageio_ffmpeg import count_frames_and_secs as C\n"
SOURCE=HEADER+"""print(imageio_ffmpeg.count_frames_and_secs('clip.avi')[0], F.count_frames_and_secs('clip.avi')[+1])
print(C('clip.avi')[-2], C('clip.avi')[-1])
"""
RATES=(1,2,4,5,10,20,25,50,100)
def chunk(kind,body):
    return kind+struct.pack('<I',len(body))+body+(b'\0' if len(body)&1 else b'')
def lst(kind,body):
    return chunk(b'LIST',kind+body)
def fixture(w,h,fps,n,payload=None):
    stride=(w*3+3)&~3;size=stride*h
    avih=chunk(b'avih',struct.pack('<14I',1000000//fps,size*fps,0,0,n,0,1,size,w,h,0,0,0,0))
    strh=chunk(b'strh',struct.pack('<4s4sIHH8I4h',b'vids',b'DIB ',0,0,0,0,1,fps,0,n,size,0xffffffff,0,0,0,w,h))
    strf=chunk(b'strf',struct.pack('<IiiHHIIiiII',40,w,h,1,24,0,size,0,0,0,0))
    hdrl=lst(b'hdrl',avih+lst(b'strl',strh+strf))
    frames=[]
    for i in range(n):
        p=bytes([i%256])*size if payload is None else payload(i,size)
        assert len(p)==size
        frames.append(chunk(b'00db',p))
    movi=lst(b'movi',b''.join(frames))
    return chunk(b'RIFF',b'AVI '+hdrl+movi)
def docs():
    rng=random.Random(1892026)
    for fps in RATES:
        for w,h,n in ((1,1,1),(3,2,7),(4,7,37),(31,31,64),(1,1,256),(64,64,256),(64,1,2),(1,64,255)):
            yield w,h,fps,n
        for _ in range(10):yield rng.randrange(1,65),rng.randrange(1,65),fps,rng.randrange(1,65)
def malformed():
    ok=fixture(3,2,25,3)
    bad=[b'',b'RIFF',ok[:12],ok[:-1],ok+b'\0',b'X'+ok[1:]]
    # Every byte in the complete fixed header/chunk framing before pixel data;
    # some modified header values are still admitted (e.g. data frame only) so
    # choose fields that must be rejected independently.
    for off in [0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60,64,68,72,76,80,84,88,92,
                96,100,104,108,112,116,120,124,128,132,136,140,144,148,152,156,160,
                164,168,172,176,180,184,188,192,196,200,204,208,212,216,220,224]:
        if off>=len(ok):continue
        # The first frame header begins at offset224; offset228 size.
        mod=bytearray(ok);mod[off]^=0x80;bad.append(bytes(mod))
    # Unsupported rate, size limits, zero frames and predeclared frame mismatch.
    bad.extend([fixture(65,1,25,3),fixture(1,65,25,3),fixture(3,2,3,3),fixture(3,2,25,0),fixture(3,2,25,257)])
    # Insert another chunk, alter RIFF and movi sizes consistently.
    pos=ok.index(b'movi')+4
    extra=chunk(b'JUNK',b'x'*4)
    out=bytearray(ok[:pos]+extra+ok[pos:])
    out[4:8]=struct.pack('<I',len(out)-8)
    movi=ok.index(b'movi')
    out[movi-4:movi]=struct.pack('<I',struct.unpack('<I',ok[movi-4:movi])[0]+len(extra))
    bad.append(bytes(out))
    return bad
def static_rejects():
    return ["C()","C('clip.avi',1)[0]","C(path='clip.avi')[0]","C('clip.avi',foo=True)[0]",
            "C('clip.avi')","C('clip.avi')[2]","C('clip.avi')[-3]","C('clip.avi')[True]","C('clip.avi')[:]",
            "i=0\nC('clip.avi')[i]","p='clip.avi'\nC(p)[0]", "C('./clip.avi')[0]",
            "C('/clip.avi')[0]","C('../clip.avi')[0]","C('clip.mp4')[0]","C('https://x/clip.avi')[0]",
            "C(b'clip.avi')[0]","C(open('MUST_NOT_EXIST','w'))[0]","C('clip.avi',**{})[0]",
            "F.get_ffmpeg_exe()","F.read_frames('clip.avi')","from imageio_ffmpeg import write_frames",
            "from imageio_ffmpeg import *","import imageio_ffmpeg as str","from imageio_ffmpeg import count_frames_and_secs as __builtins__",
            "C=2","F=2","imageio_ffmpeg=2"]
def extract(wheel,target):
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    with zipfile.ZipFile(wheel)as z:
        for n in z.namelist():
            q=Path(n)
            if not n.startswith('imageio_ffmpeg/') or n.endswith('/'):continue
            assert not q.is_absolute() and '..' not in q.parts
            z.extract(n,target)
    exe=target/'imageio_ffmpeg'/'binaries'/FFNAME
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==FFPIN
    exe.chmod(0o700)
    return exe
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();wheel=args.reference.resolve();converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    assert sys.platform=='linux' and os.uname().machine=='x86_64',"native integration checked on Linux x86_64"
    env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','IMAGEIO','FFMPEG'))}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    all_docs=list(docs());total=runs=atomic=n_errors=n_guard=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-imageio-ffmpeg-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ff=extract(wheel,ref)
        refenv=env|{"PYTHONPATH":str(ref),"IMAGEIO_FFMPEG_EXE":str(ff)}
        probe=run([sys.executable,'-S','-c',"import imageio_ffmpeg,sys; print(imageio_ffmpeg.__version__); assert sys.argv[1] in imageio_ffmpeg.__file__ and imageio_ffmpeg.get_ffmpeg_exe()==sys.argv[2]",ref,ff],folder,refenv);require(probe);assert probe.stdout==b'0.8.2\n'
        src.write_text(SOURCE)
        tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
        code=rust.read_bytes();assert b'mod py_imageio_ffmpeg' in code and b'Command::new' not in code
        # Translation cannot read the absent fixture, even before compilation.
        assert not (folder/'clip.avi').exists()
        debug=folder/'debug';opt=folder/'opt'
        for flags,binpath in [([],debug),(['-O'],opt)]:require(run([rustc,'--edition=2021',*flags,rust,'-o',binpath],folder))
        data=folder/'clip.avi';rng=random.Random(1892026)
        for i,(w,h,fps,n) in enumerate(all_docs):
            payload=lambda j,size:bytes(((j*37+k*19+i)%256 for k in range(min(size,128))))*(size//min(size,128))+bytes(((j*37+k*19+i)%256 for k in range(size%min(size,128))))
            clip=fixture(w,h,fps,n,payload);data.write_bytes(clip)
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            # Its private cwd contains the synthetic clip only; PATH is empty.
            work=folder/'native-cwd';work.mkdir(exist_ok=True,mode=0o700);(work/'clip.avi').write_bytes(clip)
            for binpath in (debug,opt):
                got=run([binpath],work,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr and (work/'clip.avi').read_bytes()==clip,(i,got.stdout,want.stdout,got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        # Reuse actual binaries for malformed stream and path access controls.
        work=folder/'reject-cwd';work.mkdir(mode=0o700);data=work/'clip.avi'
        def failure(binpath,why=b'imageio_ffmpeg:'):
            got=run([binpath],work,env|{'PATH':''})
            assert got.returncode==1 and not got.stdout and why in got.stderr and b':4:' in got.stderr and b'panicked' not in got.stderr,got
        for bad in malformed():
            data.write_bytes(bad)
            for binpath in (debug,opt):failure(binpath);n_errors+=1
        data.unlink()
        for binpath in (debug,opt):failure(binpath,b'cannot inspect fixed clip.avi');n_guard+=1
        real=work/'actual.avi';real.write_bytes(fixture(1,1,25,1));data.symlink_to(real.name)
        for binpath in (debug,opt):failure(binpath,b'owned regular file without symlink or hardlink');n_guard+=1
        data.unlink();os.link(real,data)
        for binpath in (debug,opt):failure(binpath,b'owned regular file without symlink or hardlink');n_guard+=1
        data.unlink();real.unlink();os.mkfifo(data)
        for binpath in (debug,opt):failure(binpath,b'owned regular file without symlink or hardlink');n_guard+=1
        data.unlink();data.mkdir()
        for binpath in (debug,opt):failure(binpath,b'owned regular file without symlink or hardlink');n_guard+=1
        data.rmdir();data.write_bytes(b'\0'*(4*1024*1024+1))
        for binpath in (debug,opt):failure(binpath,b'4194304-byte cap');n_guard+=1
        data.write_bytes(fixture(1,1,25,1));work.chmod(0o755)
        for binpath in (debug,opt):failure(binpath,b'owner-private cwd 0700');n_guard+=1
        work.chmod(0o700)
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
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_imageio_ffmpeg' not in b.stdout
    print(f'PASS imageio_ffmpeg: {len(all_docs)} reference clips, 2 actual native binaries/{runs} success executions, {total} exact stdout bytes, SHA {sha.hexdigest()}, {n_errors} native malformed AVI errors, {n_guard} file guard errors, {atomic} atomic rejects, 3 inert imports')
if __name__=='__main__':main()
