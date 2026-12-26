"""Pinned cssselect1.6.0 compound selector to XPath text, native Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="6df6eab9b264c0f2092a6e386b33610e1684a25e27925ecebe25e3d97cbf3525"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import cssselect\nimport cssselect as c\nfrom cssselect import GenericTranslator as T\n"
def docs():
    yield from ["div.note","a","*","_","A-B_9","#foo",".foo","*.foo","*#id","DIV.note",
        "div.foo.bar","div.foo#test","div#test.foo",".foo#x.bar","div#x#y",".x.x",
        ".a#_b","div-.a","div.note.note","a.b.c.d","a#id-1","a-b_c.X-Y_1","a"*64,
        "."+"a"*64,"a"+"#b"*16,"a"*64+"."+"b"*64,
        "a"*64+("."+"b"*64)*14+"#"+"c"*49] # exact 1024
    rng=random.Random(1742026)
    first="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
    rest=first+"0123456789-"
    def ident():
        n=rng.choice([1,2,4,8,16,32,63,64])
        return rng.choice(first)+''.join(rng.choice(rest) for _ in range(n-1))
    for i in range(730):
        tag=rng.choice([ident(),"*",""])
        parts=[rng.choice([".","#"])+ident() for _ in range(rng.randrange(17))]
        s=tag+''.join(parts)
        if s and len(s)<=1024:yield s

def fixture(rows,offset=0):
    out=[]
    names=["cssselect.GenericTranslator","c.GenericTranslator","T"]
    for i,s in enumerate(rows):
        f=names[(i+offset)%3]
        if (i+offset)%3:
            out.append(f"print({f}().css_to_xpath({s!r}))")
        else:
            out.append(f"v={s!r}\nprint({f}().css_to_xpath(v))")
    return HEADER+'\n'.join(out)+'\n'

def invalid():
    return [""," ","a "," a","a b","a>b","a+b","a~b","div,span","a|b","*|a","a:not(.b)",
        "a:hover","a[attr]","a[attr='v']","a::before","a/**/.b","a\\.b","#1","-a","._",
        "a.","a#","a..b","a##x","a**","**","a.1","a.-x","a.é","Я","a\0","a\n","a\t",
        "'a'","a#foo'","a#"+"x"*65,"x"*65,"a"+".b"*17,"a"*64+("."+"b"*64)*14+"#"+"c"*50,
        "a"*1025,"a."+("b"*2000),"a\x7f","a💡"]
# ._ is valid and deliberately excluded from invalid corpus.
def rejects():
    out=[f"T().css_to_xpath({v!r})" for v in invalid() if v!="._"]
    out += [
        "x=T()","T()","T().xpath('a')","T().css_to_xpath()","T().css_to_xpath('a','')",
        "T().css_to_xpath('a',prefix='')","T().css_to_xpath(css='a')","T().css_to_xpath(*['a'])",
        "T(1).css_to_xpath('a')","T(x=True).css_to_xpath('a')","T().css_to_xpath(None)",
        "T().css_to_xpath(1)","T().css_to_xpath(b'a')","T().css_to_xpath(True)","T().css_to_xpath(1.0)",
        "T().css_to_xpath(open('MUST_NOT_EXIST','w'))","T().css_to_xpath({})","T().css_to_xpath(['a'])",
        "from cssselect import HTMLTranslator","from cssselect import *","import cssselect as str",
        "from cssselect import GenericTranslator as __builtins__","T=1","c=1","cssselect=1",
        "T().xpath_literal('a')","T().css_to_xpath('\\ud800')"
    ]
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
    all_docs=list(docs());total=runs=atomic=runtime=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-cssselect-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import cssselect,sys; print(cssselect.__version__); assert sys.argv[1] in cssselect.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'1.6.0\n'
        for i in range(0,len(all_docs),32):
            src.write_text(fixture(all_docs[i:i+32],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_cssselect' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        # Once-only dynamic argument evaluation and alias/rebinding.
        src.write_text(HEADER+'def make() -> str:\n    print("called once")\n    return "a.X#id.b"\nx=make()\ny=x\nx="*#new"\nprint(T().css_to_xpath(y),T().css_to_xpath(x),T().css_to_xpath(make()))\n')
        want=run([sys.executable,'-S',src],folder,refenv);require(want)
        tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
        src.unlink()
        for flags in ([],['-O']):
            built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
            got=run([exe],folder,env|{'PATH':''});require(got);assert got.stdout==want.stdout and not got.stderr
            runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt in rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomic+=1
        for bad in [v for v in invalid() if v!="._"]:
            src.write_text(HEADER+f'def make() -> str:\n    print("once")\n    return {bad!r}\nprint(T().css_to_xpath(make()))\n')
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr);src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode==1 and got.stdout==b'once\n' and b'input.py:7:' in got.stderr and b'cssselect restricted selector error:' in got.stderr,(bad,got.stdout,got.stderr,got.returncode)
                runtime+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b)
            assert a.stdout==b.stdout and b'mod py_cssselect' not in b.stdout
    print(f'PASS cssselect: {len(all_docs)} reference selectors, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, {runtime} exact scoped runtime failures, 3 inert imports')
if __name__=='__main__':main()
