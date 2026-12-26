"""Pinned tinycss2 1.5.1 bounded declarations and native metadata projections."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
 "tinycss2-1.5.1-py3-none-any.whl":"3415ba0f5839c062696996998176c4a3751d18b7edaaeeb658c9ce21ec150661",
 "webencodings-0.6.1-py3-none-any.whl":"7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b",
}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import tinycss2 as t\nfrom tinycss2 import parse_declaration_list as p\n"
FLAGS=("skip_whitespace=True,skip_comments=True","skip_comments=True,skip_whitespace=True")
FIELDS=("name","lower_name","important","source_line","source_column")

def docs():
    # Each tuple states the expected number of *valid* declaration nodes;
    # all field values and metadata are compared against the pinned reference.
    yield from [("",0),("  \t\r\n\f ",0),(";; ; \t;",0),("a:b",1),("Color : red ! IMPORTANT ;",1),
                ("\r\n COLOR : Red ! IMPORTANT;\fwidth:12px; --foo:2.5%;",3),
                ("; \t; a: -1.25em; b: #abc; c: +.2;d:#3a40;;",4),
                ("width:12px;\t_height : _value",2),("--: x; -x: 1",2),
                ("--FOO: red !important;a:1%;b:1.0; C: -0.75em",4),
                ("a : "+'x'*128,1),('a'*128+":A",1),(" "*4093+"a:b",1),
                (";".join(f"a{i}:b" for i in range(64)),64)]
    rng=random.Random(1762026)
    names=["a","COLOR","font-size","_x","--","--Foo","--012","--_x","-webkit-any","Name123","--x-y","-x_","_"]
    values=["red","BLUE","-x","--","--x","_","0","+1","-.5","1.25","0.0","-0001.20","+.002",
            "16px","+.2em","-2%","0.00%","8--","1e3","1--x","#abc","#AbCd","#ABC123","#01234567"]
    spaces=[""," ","\t","\r\n","\r","\f","\n  \t","\r\n\f\r"]
    for i in range(300):
        n=rng.randrange(1,10)
        out=[]
        for j in range(n):
            name=rng.choice(names)
            value=rng.choice(values)
            flag=(rng.choice(spaces)+"!"+rng.choice(spaces)+rng.choice(["important","IMPORTANT","ImPoRtAnT"])) if rng.randrange(3)==0 else ""
            out.append(rng.choice(spaces)+name+rng.choice(spaces)+":"+rng.choice(spaces)+value+flag+rng.choice(spaces))
        if i%3==0:
            s=";"+rng.choice(spaces)+";;".join(out)+";;"
        else:
            s=";".join(out)+rng.choice(["",";"])
        yield s,n

def call(doc,i=0):
    return f"{'p' if i%2 else 't.parse_declaration_list'}({doc!r},{FLAGS[i%2]})"

def statements(doc,n,i=0):
    c=call(doc,i)
    yield f"print(len({c}),bool({c}))"
    # First/last and one interior signed index exercise metadata and
    # original-source positions; selected fields are immediate projections.
    if n:
        for idx in dict.fromkeys((0,-1,n//2,-n)):
            yield "print("+",".join(f"{c}[{idx}].{field}" for field in FIELDS)+")"

def rejects():
    x=call("a:x",1)
    out=['p()', 'p("a:b")','p("a:b",True,True)','p("a:b",skip_whitespace=True)','p("a:b",skip_comments=True)',
         'p("a:b",skip_whitespace=False,skip_comments=True)','p("a:b",skip_whitespace=True,skip_comments=1)',
         'p(input="a:b",skip_whitespace=True,skip_comments=True)',
         'p("a:b",skip_whitespace=True,skip_comments=True,other=True)',
         'p(b"a:b",skip_whitespace=True,skip_comments=True)',
         'p(open("MUST_NOT_EXIST","w"),skip_whitespace=True,skip_comments=True)[0].name',
         'x="a:b"\np(x,skip_whitespace=True,skip_comments=True)[0].name',
         'i=0\n'+x+'[i].name',x,x+'[0]',x+'[1].name',x+'[-2].name',x+'[True].name',x+'["0"].name',
         x+'[0].value',x+'[0].type',x+'[0].serialize()',x+'[0].name()',
         'len('+x+',0)','bool('+x+',0)','len('+x+',x=True)',
         'from tinycss2 import *','from tinycss2 import parse_rule_list','import tinycss2 as print',
         'from tinycss2 import parse_declaration_list as __builtins__','p=2','t=2']
    for st in (
        "a","a:",":b","a:b c","a:b\t c","a:b,c","a:b/2","a:b:2","a:x!important extra","a:x!bad","a:x!!important",
        "a:!important","a:1.","a:.","a:+","a:#1","a:#abcd1","a:#zzzz","a:#abcdefghi","a:1%%","a:1e+2",
        "a:url(https://example.invalid/x)","a:calc(1+2)","a:var(--x)","a:'x'","a:\\61","a:/*x*/b","/*x*/a:b",
        "@media{x:y}","a:{x:y}","a:[x]","a:(x)","a:x/*comment*/;b:y","a:b\x00","a:x\x0b","a:x\x7f",
        "é:x","a:é","a:x\u0085","a:\ud800","1a:x","-1a:x","a b:x","a:x y","a:#abcde","a:#abcdefgh",
        "a:"+"x"*129,"a"*129+":x"," "*4094+"a:b",";".join("a:x" for _ in range(65))
    ):
        out.append("len("+call(st,1)+")")
    out.append(call("",1)+"[0].name")
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True,help="Directory with pinned wheels")
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args();ref=args.reference.resolve();wheels=[ref/name for name in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(args.rustc);assert rustc;converter=args.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    refenv=env|{"PYTHONPATH":os.pathsep.join(map(str,wheels))}
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    cases=list(docs());total=runs=reject_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-tinycss2-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        probe=run([sys.executable,"-S","-c","import tinycss2,webencodings,sys; print(tinycss2.__version__,webencodings.__version__); assert all(p in m.__file__ for p,m in zip(sys.argv[1:],(tinycss2,webencodings)))",*wheels],folder,refenv);require(probe);assert probe.stdout==b"1.5.1 0.6.1\n"
        # Confirm actual reference node counts/types outside generated source.
        inspect="import tinycss2 as t\nfor s,n in "+repr(cases)+":\n d=t.parse_declaration_list(s,skip_whitespace=True,skip_comments=True)\n assert len(d)==n and all(v.type=='declaration' for v in d),(s,n,d)\n"
        src.write_text(inspect);require(run([sys.executable,"-S",src],folder,refenv))
        for start in range(0,len(cases),12):
            source=HEADER+"\n".join(st for i,(doc,n) in enumerate(cases[start:start+12]) for st in statements(doc,n,i))+"\n"
            src.write_text(source)
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_tinycss2" in rust.read_bytes()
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
        for header in ("import tinycss2\n","import tinycss2 as T\n","from tinycss2 import parse_declaration_list\n","from tinycss2 import parse_declaration_list as P\n"):
            src.write_text(header+"print(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_tinycss2" not in b.stdout
    print(f"PASS tinycss2: {len(cases)} reference CSS documents, {sum(n for _,n in cases)} declarations, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {reject_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
