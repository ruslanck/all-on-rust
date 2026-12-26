"""Pinned svgwrite1.4.3 rectangle-element serialization vs native Rust."""
import argparse,hashlib,itertools,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="bb6b2b5450f1edbfa597d924f9ac2dd099e625562e492021d7dd614f65f8a22d"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import svgwrite\nimport svgwrite as S\nfrom svgwrite import Drawing as D\n"
def docs():
    yield from [(0,0,0,0,'#000000'),(0,0,1,2,'#AABBCC'),(-1000000,1000000,0,1000000,'#fFfFfF'),
                (1000000,-1000000,1000000,0,'#012aBc'),(-1,-2,3,4,'#abcdef')]
    rng=random.Random(1922026)
    for x,y,w,h in itertools.product((-1000000,-1,0,1,1000000),(-1000000,0,1000000),(0,1,1000000),(0,1,1000000)):
        yield x,y,w,h,'#'+''.join(rng.choice("0123456789abcdefABCDEF")for _ in range(6))
    for _ in range(400):
        yield rng.randint(-1000000,1000000),rng.randint(-1000000,1000000),rng.randint(0,1000000),rng.randint(0,1000000),'#'+''.join(rng.choice("0123456789abcdefABCDEF")for _ in range(6))
def fixture(rows,offset=0):
    names=["svgwrite.Drawing","S.Drawing","D"]
    out=[HEADER]
    for i,(x,y,w,h,fill) in enumerate(rows):
        f=names[(i+offset)%3]
        # Check spelling of +/-0, explicit plus and reordered safe kwargs.
        coord=lambda n: str(n) if n<0 or (i%2) else '+'+str(n) if n else '-0'
        pos=f"({coord(x)},{coord(y)})";size=f"({coord(w)},{coord(h)})"
        if i%3==0:args=f"insert={pos},size={size},fill={fill!r}"
        elif i%3==1:args=f"fill={fill!r},size={size},insert={pos}"
        else:args=f"{pos},{size},fill={fill!r}"
        out += [f"print({f}().rect({args}).tostring())"]
    return '\n'.join(out)+'\n'
def rejects():
    good="D().rect((0,0),(1,2),fill='#ABCDEF').tostring()"
    out=["D()","D().rect()","D().rect((0,0),(1,2),fill='#ABCDEF')","D().tostring()",
         "D().circle(center=(0,0),r=1).tostring()","D().rect().tostring()",
         "D('MUST_NOT_EXIST').rect((0,0),(1,2),fill='#ABCDEF').tostring()",
         "D(filename='MUST_NOT_EXIST').rect((0,0),(1,2),fill='#ABCDEF').tostring()",
         "D(size=(10,10)).rect((0,0),(1,2),fill='#ABCDEF').tostring()",
         "D(debug=False).rect((0,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(1,2),fill='#ABCDEF').tostring(True)",
         "D().rect((0,0),(1,2),fill='#ABCDEF').tostring(pretty=True)",
         "D().rect((0,0),(1,2),fill='#ABCDEF').save()",
         "D().rect((0,0),size=(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(1,2),'#ABCDEF').tostring()",
         "D().rect((0,0),(1,2),fill='#ABCDEF',stroke='red').tostring()",
         "D().rect((0,0),(1,2),fill='#ABCDEF',rx=1).tostring()",
         "D().rect((0,0),(1,2),fill='#ABCDEF',style='a').tostring()",
         "D().rect((0,0),(1,2),fill='#ABCDEF',**{}).tostring()",
         "D().rect(*(0,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect([0,0],(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),[1,2],fill='#ABCDEF').tostring()",
         "D().rect((True,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,False),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(True,2),fill='#ABCDEF').tostring()",
         "D().rect((0.5,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect(('1px',0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((-1000001,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((1000001,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,-1000001),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,1000001),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(-1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(1,-1),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(1000001,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(1,1000001),fill='#ABCDEF').tostring()",
         "x=0\nD().rect((x,0),(1,2),fill='#ABCDEF').tostring()",
         "color='#ABCDEF'\nD().rect((0,0),(1,2),fill=color).tostring()",
         "D().rect((0+0,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((--1,0),(1,2),fill='#ABCDEF').tostring()",
         "D().rect((0,0),(1,2),fill=open('MUST_NOT_EXIST','w')).tostring()",
         "D().rect((0,0),(1,2),fill=b'#ABCDEF').tostring()",
         "D().rect((0,0),(1,2),fill=None).tostring()",
         "D().rect((0,0),(1,2),fill=True).tostring()",
         "D().rect((0,0),(1,2),fill=0).tostring()",
         "D().rect((0,0),(1,2),fill=f'#ABCDEF').tostring()",
         "D().rect((0,0),(1,2),fill='#ABC'+'DEF').tostring()",
         "from svgwrite import shapes","from svgwrite import *","import svgwrite as str","from svgwrite import Drawing as __builtins__",
         "D=2","S=2","svgwrite=2",
         "d=D()\nd.rect((0,0),(1,2),fill='#ABCDEF').tostring()"]
    out += [f"D().rect((0,0),(1,2),fill={v!r}).tostring()" for v in ("","#fff","red","#1234567","#12345"," #abcdef","#abcdeg","#ab\n123","#\0aaaaa","#ab\ud800123","＃abcdef","#Ａbcdef","url(#a)","<x>","&amp;","#123456\n","'\"abc","#12345678","#ffffffff","#AB CDE")]
    return out
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    all_docs=list(docs());total=runs=atomic=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-svgwrite-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import svgwrite,sys; print(svgwrite.__version__); assert sys.argv[1] in svgwrite.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'1.4.3\n'
        for i in range(0,len(all_docs),24):
            src.write_text(fixture(all_docs[i:i+24],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_svgwrite' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                assert not (folder/'noname.svg').exists()
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt in rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists() and not (folder/'noname.svg').exists()
                atomic+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_svgwrite' not in b.stdout
    print(f'PASS svgwrite: {len(all_docs)} reference rectangles, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, 3 inert imports')
if __name__=='__main__':main()
