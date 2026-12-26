"""Pinned Mistune 3.4.0 ordinary paragraphs vs actual compiled native Rust."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="d03cec4c8620f21517a996d82d14f3b59c30d79bda2cc6c56bd32b839f18ce6b"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import mistune as m\nfrom mistune import create_markdown as c\n"

def docs():
    yield from (""," ","   ","\n\n","\r\n \r\n", "A","foo ","one\nTwo","one \nTwo ",
                "one\r\nTwo\rThird","one\n\nTwo","one\n  \nTwo\r\n\rThird",
                'x "quotes" \'apostrophe\' & < >', "x&","x <","x < ","x & y","x &\nNext",
                "x <\nNext","x < \r\nNext","1.2 text","1)word","1.foo","0.1 yes","A: x",
                "A\n\u200b\n世界🦀","\ufeffabc","\u200d","\U0010ffff","\ud7ff e\u0301","\ufffd",
                "A"*4096,"🦀"*1024,"\n".join("a" for _ in range(64)),"\n"*63,
                "a"+"\n"*62+"b","a\n\n b".replace(" b","b"))
    rng=random.Random(1792026)
    heads=["A","Foo","1.2","a0","Z","Я","ё","世界","🦀","\u200b","\ufeff","é","a.b","0)word","\ud7ff","\U0010ffff"]
    terms=["a","z","'","\"","!","?","%",":",";","(",")","-","+","=",".",",","|","$","^","{","}","<>".replace("<","< "),">","& ","< ","é","ё","世界","😀","e\u0301","\u200d","\ufffd"]
    separators=["\n","\r","\r\n"]
    for i in range(600):
        out=[]
        for j in range(rng.randint(1,8)):
            if rng.randrange(4)==0:
                out.append(" "*rng.randrange(4));continue
            # A space separates every token, so no entities, URL-like text,
            # markup or hard break can arise from random concatenation.
            line=rng.choice(heads)
            for atom in rng.choices(terms,k=rng.randrange(16)):
                line+=" "+atom
            line=line.rstrip(" ")
            if rng.randrange(3)==0:line+=" "
            out.append(line)
        s=out[0]
        for line in out[1:]:s+=rng.choice(separators)+line
        if rng.randrange(4)==0:s+=rng.choice(separators)
        yield s

def statement(doc,call="c"):
    return f"print({call}()({doc!r}))"

def rejects():
    out=[
       "c()","m.create_markdown()","c()()","c()(1)","c()(b'x')","c()('x','y')","c()(s='x')",
       "c(*[])('x')","c(escape=False)('x')","c(plugins=[])('x')","c(renderer='ast')('x')",
       "c()(*['x'])","c()(open('MUST_NOT_EXIST','w'))","s='x'\nc()(s)",
       "f=c()\nf('x')","m.markdown('x')","m.html('x')",
       "from mistune import *","from mistune import markdown","import mistune as print",
       "from mistune import create_markdown as __builtins__","c=2","m=2",
    ]
    for bad in (
       "# heading","text\n# heading","- item","+ item","* item","1. item","1) item","1.","1)",
       "x\n2)","text\n---","text\n====","text\n>quote"," x","text\n indented","    x","    ","x  ","foo  \nbar",
       "x *x*","x _x_","x `code`","x [x]","x \\escaped","x ~~x~~","x # hash","x &amp;","x &#65;",
       "x &word","x <b>","x </b>","x <script>","x <!doctype>","x <https:","x http:example","x WWW.example",
       "x http://example.invalid","x https:abc","x ftp:abc","x file:abc","x mailto:abc","x a@example.invalid",
       "x / path","x \t","x\x00","x\x0b","x\x7f","x\u0085","x\u00a0","x\u3000","x\ufffe","x\uffff","x\ud800",
       "A"*4097, "🦀"*1025,"\n"*64,"a"+"\r\n"*64,
    ):
        out.append(statement(bad))
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args();wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    rustc=shutil.which(args.rustc);assert rustc;converter=args.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    refenv=env|{"PYTHONPATH":str(wheel)}
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    cases=list(docs());total=runs=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-mistune-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        probe=run([sys.executable,"-S","-c","import mistune,sys; print(mistune.__version__); assert sys.argv[1] in mistune.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b"3.4.0\n"
        for start in range(0,len(cases),32):
            source=HEADER+"\n".join(statement(doc,"c" if i%2 else "m.create_markdown") for i,doc in enumerate(cases[start:start+32]))+"\n"
            src.write_text(source)
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_mistune" in rust.read_bytes()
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
        for header in ("import mistune\n","import mistune as M\n","from mistune import create_markdown\n","from mistune import create_markdown as C\n"):
            src.write_text(header+"print(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_mistune" not in b.stdout
    print(f"PASS mistune: {len(cases)} reference paragraphs documents, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
