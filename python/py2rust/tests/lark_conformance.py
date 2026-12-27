"""Pinned Lark one exact LALR arithmetic grammar -> tree.pretty(), actual native."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={"lark-1.3.1-py3-none-any.whl":"c629b661023a014c37da873b4ff58a817398d12635d3bbb2c5a03be7fe5d1e12"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import lark\nimport lark as l\nfrom lark import Lark as L\n"
GRAMMAR=r'''start: sum
?sum: sum "+" product -> add
    | sum "-" product -> sub
    | product
?product: product "*" atom -> mul
        | product "/" atom -> div
        | atom
?atom: NUMBER -> number
     | "(" sum ")"
NUMBER: /[0-9]+/
%ignore /[ \t]+/
'''
def expr(text,i=0):return f"{('L','l.Lark','lark.Lark')[i%3]}({GRAMMAR!r},parser='lalr').parse({text!r}).pretty()"
def cases():
    simple=["0","00","0123456789012345","2+3*4","(2+3)*4","1-2-3","1-(2-3)","1/2/3","1/(2/3)"," 1\t+\t02 ","(0)","0/0","9*0", " "*1023+"1","("*16+"1"+")"*16,"+".join("1" for _ in range(64)),"+".join("(1)" for _ in range(64))]
    yield from simple
    for op in "+-*/":
        for op2 in "+-*/":
            for a,b,c in [("1","2","3"),("0","00","01"),("9999999999999999","7","1234567890123456")]:
                yield a+op+b+op2+c;yield "("+a+op+b+")"+op2+c;yield a+op+"("+b+op2+c+")"
    rng=random.Random(2192026)
    def tree(n):
        if n==1:return "".join(rng.choices("0123456789",k=rng.randrange(1,17)))
        k=rng.randrange(1,n);a,b=tree(k),tree(n-k);op=rng.choice("+-*/")
        white=lambda:rng.choice((""," ","  ","\t"," \t "))
        return ("("+a+white()+op+white()+b+")") if rng.random()<.66 else a+white()+op+white()+b
    for _ in range(512):
        yield tree(rng.randrange(1,22))
def malformed():
    return [""," ","\t","1 2","1\t2","1\n2","1\r+2","１+2","١","1.0","1e2","-1","+1","1++2","1+-2","1**2","1//2","1/","(1","1)","()","( )","1(2)","(1)(2)","(1)2","1,2","1_2","1%2","1^2","x","1;2","1#x","1\x00","1\u00a0","1"+" "*1024,"("*17+"1"+")"*17,"9"*17,"+".join("1" for _ in range(65)),"+".join("(1)" for _ in range(65))]
def static_rejects():
    g=repr(GRAMMAR)
    return [f"print({expr(s)})\n" for s in malformed()]+[
      f"print(L({g},parser='lalr').parse('\\ud800').pretty())\n",
      f"print(L({repr(GRAMMAR.rstrip())},parser='lalr').parse('1').pretty())\n",
      f"print(L({g}).parse('1').pretty())\n",
      f"print(L({g},parser='earley').parse('1').pretty())\n",
      f"print(L({g},parser='lalr',lexer='basic').parse('1').pretty())\n",
      f"print(L({g},'lalr').parse('1').pretty())\n",
      f"print(L(grammar={g},parser='lalr').parse('1').pretty())\n",
      f"g={g}\nprint(L(g,parser='lalr').parse('1').pretty())\n",
      f"x='1'\nprint(L({g},parser='lalr').parse(x).pretty())\n",
      f"print(L({g},parser='lalr').parse(text='1').pretty())\n",
      f"print(L({g},parser='lalr').parse('1',start='start').pretty())\n",
      f"print(L({g},parser='lalr').parse(b'1').pretty())\n",
      f"print(L({g},parser='lalr').parse('1').pretty(indent_str=' '))\n",
      f"print(L({g},parser='lalr').parse('1').pretty(' '))\n",
      f"print(L({g},parser='lalr').parse('1').data)\n",
      f"p=L({g},parser='lalr')\nprint(p.parse('1').pretty())\n",
      f"t=L({g},parser='lalr').parse('1')\nprint(t.pretty())\n",
      "from lark import Transformer\nprint(1)\n",
      "from lark import *\nprint(1)\n",
      "from lark import Lark as print\nprint(1)\n",
      f"L=1\nprint(L({g},parser='lalr').parse('1').pretty())\n",
      f"l=1\nprint(l.Lark({g},parser='lalr').parse('1').pretty())\n",
      f"x=L\nprint(x({g},parser='lalr').parse('1').pretty())\n",
      f"print(l.Lark.open('file.lark',parser='lalr').parse('1').pretty())\n",
      f"print(L({g},parser='lalr',transformer=None).parse('1').pretty())\n"]
def rustlit(s):return '"'+''.join('\\\\' if c=='\\' else '\\"' if c=='"' else c if 32<=ord(c)<=126 else '\\u{'+format(ord(c),'x')+'}' for c in s)+'"'
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheels=[a.reference.resolve()/n for n in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=static_count=runtime_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-lark-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        with ZipFile(wheels[0]) as z:
            for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
            z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import lark,sys,importlib.metadata as m; assert sys.argv[1] in lark.__file__; print(m.version('lark'))",deps],folder,refenv);require(probe)
        assert probe.stdout==b"1.3.1\n"
        for start in range(0,len(docs),64):
            batch=docs[start:start+64];statements=[]
            for i,text in enumerate(batch):
                x=expr(text,i)
                if i%7==0:statements.append(f"x={x}\nprint(x)\nprint(len(x))\nprint(x+'!')\n")
                else:statements.append(f"print({x})\n")
            src.write_text(HEADER+"".join(statements))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_lark" in rust.read_bytes()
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
        native=(converter.parent/"native/lark.rs").read_text();runtime=(converter.parent/"runtime.rs").read_text()
        bad=malformed()
        rust.write_text('const PY_SOURCE:&str="direct-lark";\n'+runtime+"\nmod py_lark {\n"+native+"\n}\n"+
                        "fn main(){ let args:Vec<String>=std::env::args().collect(); let i:usize=args[1].parse().unwrap(); let s=["+",".join(rustlit(v) for v in bad)+"][i];"+
                        'let _=py_lark::pretty(s,(1,1));}')
        for flags in ([],["-O"]):
            built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
            for i,text in enumerate(bad):
                got=run([exe,str(i)],folder,env|{"PATH":""})
                assert got.returncode and not got.stdout and b"ValueError: lark outside bounded fixed arithmetic grammar" in got.stderr,(i,text,got.stderr)
                runtime_count+=1
        for text in ("import lark\nprint(1)\n","from lark import Lark\nprint(1)\n"):
            src.write_text(text);require(run([sys.executable,converter,src,"-o",rust],folder));assert b"mod py_lark" not in rust.read_bytes()
    print(f"PASS {len(docs)} valid expressions/{runs} actual binaries/{total} exact stdout bytes SHA{sha.hexdigest()}, {static_count} atomic rejects, {runtime_count} actual native rejects; 2 inert")
if __name__=="__main__":main()
