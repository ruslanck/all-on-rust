"""Pinned Beautiful Soup 4.15.0 title subset vs actual compiled native Rust."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
 "beautifulsoup4-4.15.0-py3-none-any.whl":"d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9",
 "soupsieve-4.1.6-py3-none-any.whl":"85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808",
 "typing_extensions-4.16.0-py3-none-any.whl":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",
}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import bs4 as b\nfrom bs4 import BeautifulSoup as B\n"
def docs():
    yield from ["<title></title>","<title> </title>","<title> \r\n\t \f </title>",
                "<title>\r</title>","<title>\f</title>","<title> \u3000\x85\u00a0 </title>",
                "<title>  a\r\nb\r\t \n  </title>","<title>Я🦀 &amp;lt; &nbsp; &apos;&quot;&gt;&lt;</title>",
                "<title>greater > and \ufeff\ufffe\uffff\U0010ffff</title>",
                "\n<HTML><head ><TITLE >Hello</title \t></HEAD><body>abc &lt; &nbsp;</BODY></HTML >\r",
                "<html><head><title></title></head></html>",
                "<html><head><title>\n\t</title></head><body></body></html>",
                "<title>"+'x'*4081+"</title>",
                "<title>"+'🦀'*1020+'x'+"</title>"]
    rng=random.Random(1702026)
    atoms=["a","Я","🦀","e\u0301","\r","\r\n","\t","\n","\f"," ","\x85","\u2028","\u2029","\u3000","\ufeff",
           "\ufffd","\uffff","\U0010ffff","&amp;","&lt;","&gt;","&quot;","&apos;","&nbsp;","&amp;nbsp;",">"]
    spaces=[""," ","\r\n","\t\f","\n  "]
    def tag(name,close=False):
        name="".join(ch.upper() if rng.randrange(2) else ch for ch in name)
        return ("</" if close else "<")+name+rng.choice(spaces)+">"
    for i in range(650):
        text="".join(rng.choices(atoms,k=rng.randrange(30)))
        title=tag("title")+text+tag("title",True)
        if i%3==0:
            body=tag("body")+"".join(rng.choices(atoms,k=rng.randrange(20)))+tag("body",True) if i%2 else ""
            title=tag("html")+rng.choice(spaces)+tag("head")+rng.choice(spaces)+title+rng.choice(spaces)+tag("head",True)+rng.choice(spaces)+body+rng.choice(spaces)+tag("html",True)
        yield rng.choice(spaces)+title+rng.choice(spaces)

def statement(doc,call="B"):
    return f"print({call}({doc!r}, 'html.parser').find('title').get_text())"

def rejects():
    x='B("<title>x</title>","html.parser")'
    good=x+'.find("title").get_text()'
    out=[
       'B()','B("<title>x</title>")',x,x+'.find("title")',x+'.find("body").get_text()',
       x+'.find(name="title").get_text()',x+'.find("title",recursive=False).get_text()',
       x+'.find("title").get_text(strip=True)',x+'.find("title").get_text(" ")',
       x+'.find("title").text',x+'.select("title")',
       'B("<title>x</title>","lxml").find("title").get_text()',
       'B("<title>x</title>","html5lib").find("title").get_text()',
       'B(b"<title>x</title>","html.parser").find("title").get_text()',
       'B("<title>x</title>",features="html.parser").find("title").get_text()',
       'B("<title>x</title>","html.parser",parse_only=None).find("title").get_text()',
       'B(*["<title>x</title>","html.parser"]).find("title").get_text()',
       's="<title>x</title>"\nB(s,"html.parser").find("title").get_text()',
       'q="title"\n'+x+'.find(q).get_text()',
       'B(open("MUST_NOT_EXIST","w"),"html.parser").find("title").get_text()',
       'from bs4 import *','from bs4 import Tag','import bs4 as print','from bs4 import BeautifulSoup as __builtins__',
       'B=2','b=2',
    ]
    for markup in [
       "", "plain", " <title>x</title>tail", "<title>", "<title>x", "<title>x</Title", "<title/>",
       "< title>x</title>", "<title>x</ title>", "<title lang='en'>x</title>", "<title a>x</title>",
       "<title>x</title><title>y</title>", "<title><b>x</b></title>", "<title>x<y</title>", "<title>x</title >!",
       "<TITLEX>x</TITLEX>", "<titlex>x</titlex>", "<title>x</titlex>", "<html><title>x</title></html>",
       "<html><head></head><body><title>x</title></body></html>",
       "<html><head><title>x</title></head><body><p>body</p></body></html>",
       '<html lang="en"><head><title>x</title></head></html>', "<html><head><meta /><title>x</title></head></html>",
       "<html><head><title>x</title><title>y</title></head></html>",
       "<html><head><title>x</title></head><body>x</body><body>y</body></html>",
       "<html><head><title>x</title></head>body</html>", "<html><head><title>x</title></head>",
       "<!DOCTYPE html><html><head><title>x</title></head></html>",
       '<!DOCTYPE html SYSTEM "unread-file"><title>x</title>', "<!--x--><title>x</title>",
       "<title><!--x-->y</title>", "<title><![CDATA[x]]></title>", "<title><?x?></title>",
       "<title>&copy;</title>", "<title>&#x41;</title>", "<title>&#65;</title>", "<title>&AMP;</title>",
       "<title>&amp</title>", "<title>&</title>", "<title>&unknown;</title>",
       "<title>\x00</title>","<title>\x0b</title>","<title>\x7f</title>","<title>\ud800</title>",
       "\u00a0<title>x</title>", "<title\u00a0>x</title>", "<title>x</title\u0085>", "<title>"+'x'*4082+"</title>",
       "<html><head><title>x</title></head><body>&#1;</body></html>",
    ]:
        out.append(statement(markup))
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True,help="Directory with exactly pinned reference wheels")
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args();ref=args.reference.resolve()
    wheels=[ref/name for name in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(args.rustc);assert rustc;converter=args.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    refenv=env|{"PYTHONPATH":os.pathsep.join(map(str,wheels))}
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    cases=list(docs());total=runs=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-bs4-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        probe=run([sys.executable,"-S","-c","import bs4,soupsieve,typing_extensions,importlib.metadata as m,sys; print(m.version('beautifulsoup4'),m.version('soupsieve'),m.version('typing-extensions')); assert all(p in mod.__file__ for p,mod in zip(sys.argv[1:],(bs4,soupsieve,typing_extensions)))",*wheels],folder,refenv);require(probe);assert probe.stdout==b"4.15.0 4.1.6 4.16.0\n"
        for start in range(0,len(cases),32):
            src.write_text(HEADER+"\n".join(statement(d, "B" if i%2 else "b.BeautifulSoup") for i,d in enumerate(cases[start:start+32]))+"\n")
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_bs4" in rust.read_bytes()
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
        for header in ("import bs4\n","import bs4 as X\n","from bs4 import BeautifulSoup\n","from bs4 import BeautifulSoup as S\n"):
            src.write_text(header+"print(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_bs4" not in b.stdout
    print(f"PASS bs4: {len(cases)} reference projections, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
