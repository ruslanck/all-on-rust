"""Pinned python-barcode0.16.1 EAN-13 full-code serialization vs native Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="5776567478c9a0dae473374bb86631ba0b5ea99aaf302763b364e367ac51f367"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import barcode\nimport barcode as B\nfrom barcode import get_barcode_class as C\n"
def docs():
    yield from ["400638133393","4006381333931","4006381333939","000000000000","0000000000009","123456789012","1234567890120",
                "0123456789010","9999999999999","999999999999"]
    for d in range(10):
        p=str(d)*12
        yield p
        for c in range(10):yield p+str(c)
    for i in range(12):
        for d in range(10):
            p="0"*i+str(d)+"0"*(11-i)
            yield p
            yield p+"9"
    rng=random.Random(1972026)
    for _ in range(400):
        p=''.join(str(rng.randrange(10))for _ in range(12))
        yield p
        yield p+str(rng.randrange(10))
def fixture(rows,offset=0):
    names=["barcode.get_barcode_class","B.get_barcode_class","C"]
    return HEADER+'\n'.join(f"print({names[(i+offset)%3]}('ean13')({digits!r}).get_fullcode())" for i,digits in enumerate(rows))+'\n'
def rejects():
    bad=["","1","12345678901","0"*14,"123456789012345","x12345678901","12345678901x","1234 6789012","123456789012 ",
         " 12345678901","12345678901\n","123456789012\r","12345678901\0","123456789012\t",
         "١٢٣٤٥٦٧٨٩٠١٢","１２３４５６７８９０１２","²12345678901","¹12345678901","12345678901é","12345678901\ud800",
         "-12345678901","+12345678901","12345678901.2","12345678901,2"]
    out=[f"C('ean13')({s!r}).get_fullcode()"for s in bad]
    out += ["C('ean13')","C('ean13')('123456789012')","C('EAN13')('123456789012').get_fullcode()",
            "C('ean8')('123456789012').get_fullcode()","C('code128')('123456789012').get_fullcode()",
            "C(name='ean13')('123456789012').get_fullcode()","C('ean13',None)('123456789012').get_fullcode()",
            "C('ean13')().get_fullcode()","C('ean13')('123456789012',None).get_fullcode()",
            "C('ean13')('123456789012',writer=None).get_fullcode()","C('ean13')('123456789012',no_checksum=True).get_fullcode()",
            "C('ean13')(ean='123456789012').get_fullcode()","C('ean13')('123456789012').get_fullcode(True)",
            "C('ean13')('123456789012').get_fullcode(x=True)","C('ean13')('123456789012').save('MUST_NOT_EXIST')",
            "C('ean13')('123456789012').render()","C('ean13')('123456789012').build()",
            "C('ean13')(open('MUST_NOT_EXIST','w')).get_fullcode()",
            "C('ean13')(123456789012).get_fullcode()","C('ean13')(b'123456789012').get_fullcode()",
            "C('ean13')(None).get_fullcode()","C('ean13')(True).get_fullcode()",
            "C('ean13')(f'123456789012').get_fullcode()","C('ean13')('123456'+'789012').get_fullcode()",
            "s='123456789012'\nC('ean13')(s).get_fullcode()","name='ean13'\nC(name)('123456789012').get_fullcode()",
            "C('ean13')(*['123456789012']).get_fullcode()","C('ean13')('123456789012',**{}).get_fullcode()",
            "B.EAN13('123456789012').get_fullcode()","from barcode import EAN13","from barcode import *",
            "import barcode as str","from barcode import get_barcode_class as __builtins__",
            "C=2","B=2","barcode=2","clazz=C('ean13')\nclazz('123456789012').get_fullcode()"]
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
    with tempfile.TemporaryDirectory(prefix='aor-barcode-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import barcode,sys; assert sys.argv[1] in barcode.__file__",wheel],folder,refenv);require(probe)
        for i in range(0,len(all_docs),48):
            src.write_text(fixture(all_docs[i:i+48],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_barcode' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt in rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists() and not (folder/'MUST_NOT_EXIST.svg').exists()
                atomic+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_barcode' not in b.stdout
    print(f'PASS barcode: {len(all_docs)} reference EAN codes, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, 3 inert imports')
if __name__=='__main__':main()
