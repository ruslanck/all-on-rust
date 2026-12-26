"""Pinned qrcode8.3.1 full v1-L mask0 byte matrix parity vs Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="2676ce398e63997f1b56398940dd7371188de4953c6443f42f4d039f17a0f905"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import qrcode\nimport qrcode as Q\nfrom qrcode import QRCode as C, ERROR_CORRECT_L as L\nfrom qrcode.util import QRData as D, MODE_8BIT_BYTE as B\nimport qrcode.util as U\nimport qrcode.constants as K\nfrom qrcode import util as V, constants as W\n"
CONSTRUCTOR="C(version=1,error_correction=L,box_size=1,border=0,mask_pattern=0)"
ADD="q.add_data(D(b'x',mode=B),optimize=0)"
MAKE="q.make(fit=False)"
def docs():
    yield from [b"1",b"HELLO",b"\0",b"\x7f",b"\0\x7f",b"abcdefghijklmnopq",b"00000000000000000",b"ABCDEFGHIJKLMNOPQ",b"a"*17]
    for b in range(128):
        yield bytes([b])
        yield bytes([b])*17
    rng=random.Random(1952026)
    for n in range(1,18):
        for _ in range(16):
            yield bytes(rng.randrange(128) for _ in range(n))
def expr(data,i):
    ctor=["qrcode.QRCode(version=1,error_correction=qrcode.constants.ERROR_CORRECT_L,box_size=1,border=0,mask_pattern=0)",
          "Q.QRCode(mask_pattern=0,border=0,version=1,box_size=1,error_correction=K.ERROR_CORRECT_L)",
          CONSTRUCTOR,
          "C(version=1,error_correction=W.ERROR_CORRECT_L,box_size=1,border=0,mask_pattern=0)"][i%4]
    mode=["qrcode.util.QRData("+repr(data)+",mode=qrcode.util.MODE_8BIT_BYTE)",
          "U.QRData("+repr(data)+",mode=U.MODE_8BIT_BYTE)",
          "D("+repr(data)+",mode=B)",
          "V.QRData("+repr(data)+",mode=V.MODE_8BIT_BYTE)"][i%4]
    return ctor,mode
def fixture(rows,offset=0):
    out=[HEADER]
    for i,data in enumerate(rows):
        ctor,mode=expr(data,i+offset)
        out+=["q="+ctor,"a=q",f"a.add_data({mode},optimize=0)","q.make(fit=False)","m=a.get_matrix()",
              "print(m)","print(len(m),bool(m),len(m[0]),bool(m[-1]),m[0][0],m[-1][-1])",
              f"print(m[{i%21}],m[{-1-i%21}][+0])", "r=m[0]", "print(str(r),r[-21],r[+20])"]
        if i%7==0:
            out+=["q="+CONSTRUCTOR,"print(a.get_matrix()[0],r)"]
    return '\n'.join(out)+'\n'
def rejects():
    out=["C()","C(version=1,error_correction=L,box_size=1,border=0,mask_pattern=1)",
        "C(version=1,error_correction=1,box_size=1,border=0,mask_pattern=0)",
        "C(version=True,error_correction=L,box_size=1,border=0,mask_pattern=0)",
        "C(version=2,error_correction=L,box_size=1,border=0,mask_pattern=0)",
        "C(version=1,error_correction=L,box_size=2,border=0,mask_pattern=0)",
        "C(version=1,error_correction=L,box_size=1,border=4,mask_pattern=0)",
        "C(version=1,error_correction=L,box_size=1,border=0,mask_pattern=0,image_factory=None)",
        "C(1,L,1,0,mask_pattern=0)",
        "D(b'x',mode=B)","from qrcode import QRData","from qrcode.util import MODE_NUMBER",
        "from qrcode.constants import ERROR_CORRECT_H","from qrcode import *","import qrcode as str",
        "from qrcode import QRCode as __builtins__","C=2","D=2","Q=2","qrcode=2",
        f"q={CONSTRUCTOR}\nq.add_data(b'x',optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x'),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D('x',mode=B),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x',mode=4),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x',mode=B,check_data=False),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x',mode=B))",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x',mode=B),optimize=1)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x',mode=B),optimize=False)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'x',mode=B),**{{}})",
        f"q={CONSTRUCTOR}\nq.add_data(D(open('MUST_NOT_EXIST','w'),mode=B),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'',mode=B),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'123456789012345678',mode=B),optimize=0)",
        f"q={CONSTRUCTOR}\nq.add_data(D(b'\\xff',mode=B),optimize=0)",
        f"q={CONSTRUCTOR}\nb=b'x'\nq.add_data(D(b,mode=B),optimize=0)",
        f"q={CONSTRUCTOR}\nq.make()",
        f"q={CONSTRUCTOR}\nq.make(fit=True)",
        f"q={CONSTRUCTOR}\nq.make(fit=0)",
        f"q={CONSTRUCTOR}\nq.get_matrix(1)",
        f"q={CONSTRUCTOR}\nq.make_image()",
        f"q={CONSTRUCTOR}\nq.clear()",
        f"q={CONSTRUCTOR}\nprint(q)",
        f"q={CONSTRUCTOR}\nbool(q)",
        f"q={CONSTRUCTOR}\nq.version=2",
        f"q={CONSTRUCTOR}\nq==q",
        f"q={CONSTRUCTOR}\nq is q",
        f"q={CONSTRUCTOR}\nq='x'"]
    setup=f"q={CONSTRUCTOR}\n{ADD}\n{MAKE}\nm=q.get_matrix()\n"
    out += [setup+s for s in ["m[True]","m[21]","m[-22]","m[0:1]","m[0][True]","m[0][20+1]","m[0][21]","m[0][-22]","m[0][:]",
                              "i=0\nm[i]","m[0]=[1]","m[0][0]=False","m.append([1])","m[0].append(True)",
                              "m==m","m is m","m[0]==m[1]","for r in m:\n    print(r)","m+ m","m[0]+m[1]"]]
    return out
def runtime_rejects():
    setup="q="+CONSTRUCTOR+"\n"
    return [(setup+"q.make(fit=False)\n","requires one add_data"),
            (setup+"print(q.get_matrix())\n","requires explicit make"),
            (setup+ADD+"\nprint(q.get_matrix())\n","requires explicit make"),
            (setup+ADD+"\n"+ADD+"\n","exactly one add_data"),
            (setup+ADD+"\n"+MAKE+"\n"+MAKE+"\n","no previous make"),
            (setup+ADD+"\n"+MAKE+"\n"+ADD+"\n","exactly one add_data"),
            (setup+"a=q\n"+ADD+"\na.add_data(D(b'y',mode=B),optimize=0)\n","exactly one add_data")]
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
    all_docs=list(docs());total=runs=atomic=n_errors=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-qrcode-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import qrcode,sys; assert sys.argv[1] in qrcode.__file__ and qrcode.ERROR_CORRECT_L==1",wheel],folder,refenv);require(probe)
        for i in range(0,len(all_docs),24):
            src.write_text(fixture(all_docs[i:i+24],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            code=rust.read_bytes();assert b'mod py_qrcode' in code and b'mod py_qr_v1' in code
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt,why in runtime_rejects():
            src.write_text(HEADER+stmt)
            require(run([sys.executable,converter,src,'-o',rust],folder));src.unlink()
            for flags in ([],['-O']):
                require(run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder))
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode==1 and not got.stdout and why.encode() in got.stderr and b'panicked' not in got.stderr,(why,got)
                n_errors+=1
        for stmt in rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomic+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_qrcode' not in b.stdout
    print(f'PASS qrcode: {len(all_docs)} full reference matrices, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {n_errors} native state errors, {atomic} atomic rejects, 7 inert imports')
if __name__=='__main__':main()
