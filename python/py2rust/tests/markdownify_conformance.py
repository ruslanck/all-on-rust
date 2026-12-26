"""Pinned markdownify single literal emphasis tag vs compiled Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "markdownify-1.2.4-py3-none-any.whl":"e0375484fdd2bb007e86779fe34c59673d0011b14f8299953aaf0bf092269220",
 "beautifulsoup4-4.15.0-py3-none-any.whl":"d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9",
 "soupsieve-4.1.6-py3-none-any.whl":"85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808",
 "typing_extensions-4.16.0-py3-none-any.whl":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import markdownify\nimport markdownify as m\nfrom markdownify import markdownify as M\n"
TAGS=("strong","b","em","i")
ALPHABET="".join(chr(n) for n in list(range(32,127))+list(range(0xa1,0x100))+list(range(0x400,0x500)) if chr(n) not in "<>&/\\:@[]`")
def html(tag,body):return f"<{tag}>{body}</{tag}>"
def cases():
    simple=[""," ","  ","  text  ","a  b","a   b"," a b ","a*b_c","***","___","&amp;","&quot;","&#39;","a&amp;b","Русский Ё ё","Café","a-b + c # x ! ? . , ;","(x)","a~b","a=b","a|b","a^b","a$%","a\"b'c"," &amp; ","&amp;quot;","&amp;#39;","&amp;amp;","&amp;lt;","**_"," _* ","x"*256,"&amp;"*256,"&quot;"*256,"&#39;"*256," "*256,"*"*256,"Я"*256]
    for tag in TAGS:
        yield from (html(tag,s) for s in simple)
        yield from (html(tag,c) for c in ALPHABET)
    rng=random.Random(2152026);atoms=list(ALPHABET)+["&amp;","&quot;","&#39;"," "," "]
    for i in range(512):
        yield html(TAGS[i%4],"".join(rng.choices(atoms,k=rng.randrange(0,257))))
def malformed():
    return ["","text","<strong>text","text</strong>","<strong>text</b>","<Strong>text</Strong>","<strong/>",
        " <strong>text</strong>","<strong>text</strong> ","<strong a='b'>text</strong>","<strong >text</strong>",
        "<strong><b>x</b></strong>","<strong>x</strong><strong>y</strong>","<p>x</p>","<script>x</script>",
        "<strong><!--x--></strong>","<strong>&nbsp;</strong>","<strong>&lt;</strong>","<strong>&gt;</strong>",
        "<strong>&apos;</strong>","<strong>&#x27;</strong>","<strong>&#039;</strong>","<strong>&AMP;</strong>",
        "<strong>&amp</strong>","<strong>&</strong>","<strong>a&b</strong>","<strong>&unknown;</strong>",
        "<strong>a<b</strong>","<strong>a>b</strong>","<strong>a/b</strong>","<strong>a\\b</strong>",
        "<strong>https://invalid.invalid</strong>","<strong>a:b</strong>","<strong>a@b</strong>","<strong>[x]</strong>",
        "<strong>`x`</strong>","<strong>x\t y</strong>","<strong>x\r y</strong>","<strong>x\n y</strong>",
        "<strong>\x00</strong>","<strong>\x7f</strong>","<strong>\x80</strong>","<strong>\xa0</strong>","<strong>Ā</strong>","<strong>😀</strong>",
        "<strong>\u2003</strong>","<strong>\ufffd</strong>",html("strong","x"*257),html("strong","&amp;"*257),html("i","x"*4096)]
def static_rejects():
    s=repr(html("strong","text"))
    return [f"print(M({text!r}))\n" for text in malformed()]+[
        "print(M('\\ud800'))\n",f"d={s}\nprint(M(d))\n",f"print(M({s},heading_style='ATX'))\n",
        f"print(M(html={s}))\n",f"print(M({html('strong','text').encode()!r}))\n","print(M(1))\n","print(M())\n",
        f"print(m.convert({s}))\n",f"print(m.MarkdownConverter())\n","from markdownify import *\nprint(1)\n",
        "from markdownify import markdownify as print\nprint(1)\n",f"M=1\nprint(M({s}))\n",f"m=1\nprint(m.markdownify({s}))\n",
        f"x=M\nprint(x({s}))\n","from markdownify import MarkdownConverter\nprint(1)\n"]
def rustlit(s):
    return '"'+''.join('\\\\' if c=='\\' else '\\"' if c=='"' else c if 32<=ord(c)<=126 else '\\u{'+format(ord(c),'x')+'}' for c in s)+'"'
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheels=[a.reference.resolve()/n for n in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=static_count=runtime_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-markdownify-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for w in wheels:
            with ZipFile(w) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import markdownify,bs4,soupsieve,typing_extensions,sys,importlib.metadata as m; assert all(sys.argv[1] in x.__file__ for x in (markdownify,bs4,soupsieve,typing_extensions)); print(m.version('markdownify'),m.version('beautifulsoup4'),m.version('soupsieve'),m.version('typing-extensions'))",deps],folder,refenv);require(probe)
        assert probe.stdout==b"1.2.4 4.15.0 4.1.6 4.16.0\n"
        for start in range(0,len(docs),64):
            batch=docs[start:start+64];statements=[]
            for i,text in enumerate(batch):
                f=("M","m.markdownify","markdownify.markdownify")[i%3]
                if i%7==0:statements.append(f"x={f}({text!r})\nprint(x)\nprint(len(x))\nprint(x+'!')\n")
                else:statements.append(f"print({f}({text!r}))\n")
            src.write_text(HEADER+"".join(statements))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_markdownify" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout==want.stdout,(start,flags,got.stdout[-200:],want.stdout[-200:])
                sha.update(got.stdout);total+=len(got.stdout);runs+=1
        for stmt in static_rejects():
            src.write_text(HEADER+stmt)
            for mode in ("stdout","absent","existing"):
                rust.unlink(missing_ok=True)
                if mode=="existing":rust.write_bytes(b"UNCHANGED")
                got=run([sys.executable,converter,src,*([] if mode=="stdout" else ["-o",rust])],folder)
                assert got.returncode and not got.stdout and b"Traceback" not in got.stderr,(stmt[:200],mode,got.stdout[-800:],got.stderr)
                if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
                else:assert not rust.exists()
                static_count+=1
        # Exact native parser using repository runtime, malformed synthetic
        # literals embedded in a test harness only; no external input parsing.
        native=(converter.parent/"native/markdownify.rs").read_text();runtime=(converter.parent/"runtime.rs").read_text()
        bad=malformed()
        rust.write_text('const PY_SOURCE:&str="direct-markdownify";\n'+runtime+"\nmod py_markdownify {\n"+native+"\n}\n"+
                        "fn main(){ let args:Vec<String>=std::env::args().collect(); let i:usize=args[1].parse().unwrap(); let s=["+",".join(rustlit(v) for v in bad)+"][i];"+
                        'let _=py_markdownify::markdownify(s,(1,1));}')
        for flags in ([],["-O"]):
            built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
            for i,text in enumerate(bad):
                got=run([exe,str(i)],folder,env|{"PATH":""})
                assert got.returncode and not got.stdout and b"ValueError: markdownify outside bounded single emphasis tag grammar" in got.stderr,(i,text,got.stderr)
                runtime_count+=1
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for h in HEADER.splitlines()+["from markdownify import markdownify"]:
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_markdownify" not in b.stdout
    print(f"PASS markdownify: {len(docs)} valid synthetic HTML, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {runtime_count} direct native malformed rejects, {static_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
