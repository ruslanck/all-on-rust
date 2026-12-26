"""Pinned vobject bounded synthetic vCard FN projections vs native Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "vobject-0.9.12-py2.py3-none-any.whl":"47c043daae3bf7a11170ab8c2e5a5f96379fd44fa6dc9a3ecf36e69fb853592e",
 "python_dateutil-2.9.0.post0-py2.py3-none-any.whl":"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
 "six-1.17.0-py2.py3-none-any.whl":"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
 "pytz-2026.6-py2.py3-none-any.whl":"7fed3fee8fd6bd4a2b7b75a8d56021d0624127bf69bd5691f115db929ac570b3",
 "tzdata-2026.6-py2.py3-none-any.whl":"0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import vobject\nimport vobject as v\nfrom vobject import readOne as R\nfrom vobject import readOne\n"
def wire(raw,eol="\n",folds=()):
    return eol.join(["BEGIN:VCARD","VERSION:3.0","N:;;;;","FN:"+raw,*folds,"END:VCARD",""])
def ordinary(c):
    n=ord(c);return c=="\t" or 32<=n<=126 or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff
def encode(text):
    return "".join({"\\":"\\\\","\n":"\\n",",":"\\,",";":"\\;"}.get(c,c) for c in text)
def cases():
    cases0=[""," ","  Synthetic  ","\tA\t","Synthetic name","\\,\\;\\\\\\n","\\N","Æ Русский 😀","漢字 العربية हिन्दी","\u2028\u2029","\ufdd0\ufffd\U0010ffff","name = value","quoted ordinary"]
    for raw in cases0:
        yield wire(raw);yield wire(raw,"\r\n")
    for raw,folds in [("A",(" B","\tC")),("x\\",(" ,y",)),("a\\",("\tnB",)),("x",("  y"," \tz")),("",(" A",)*16),(" ",(" \t",)),("x\\",(" \\",)),("x\\",(" ;",))]:
        for eol in ("\n","\r\n"):yield wire(raw,eol,folds)
    alphabet="".join(chr(i) for i in range(32,127) if chr(i) not in ",;:/@\\")
    for c in alphabet:yield wire(c)
    for n in list(range(0xa0,0x100))+list(range(0x400,0x500))+[0x100,0x17f,0x200b,0x2028,0x2029,0x2066,0xd7ff,0xe000,0xfdd0,0xfdef,0xfffd,0x10000,0x1fffe,0x1ffff,0x10fffe,0x10ffff,0xfeff]:
        yield wire(chr(n))
    yield wire("a"*256);yield wire("\\\\"*256);yield wire("\\n"*256);yield wire("\U0010ffff"*256)
    rng=random.Random(2142026)
    def scalar():
        while True:
            c=chr(rng.randrange(0x110000))
            if ordinary(c) and c not in ":/@":return c
    atoms=list(alphabet)+["\\","\n",",",";","\t","Я","😀","\U0010ffff"]
    for _ in range(360):
        text="".join((rng.choice(atoms) if rng.random()<0.5 else scalar()) for _ in range(rng.randrange(0,257)))
        raw=encode(text)
        if "quoted-printable" in raw.lower():continue
        cuts=sorted(rng.sample(range(1,len(raw)),min(max(0,len(raw)-1),rng.randrange(0,17)))) if raw else []
        parts=[raw[a:b] for a,b in zip([0,*cuts],[*cuts,len(raw)])]
        yield wire(parts[0],rng.choice(("\n","\r\n")),tuple(rng.choice((" ","\t"))+s for s in parts[1:]))
def malformed():
    valid=wire("Synthetic")
    bad=["","x",valid.rstrip("\n")," "+valid,valid+"\n",valid.replace("BEGIN:VCARD","BEGIN:VCARD2"),valid.replace("VERSION:3.0","VERSION:2.1"),
        valid.replace("N:;;;;\n",""),valid.replace("N:;;;;","N:Synthetic;;;;"),valid.replace("FN:","fn:"),valid.replace("FN:","FN;TYPE=TEXT:"),
        valid.replace("END:VCARD","EMAIL:test@example.invalid\nEND:VCARD"),valid.replace("END:VCARD","PHOTO;VALUE=URI:https://invalid.invalid/x\nEND:VCARD"),
        valid.replace("END:VCARD","END:VCARD\nBEGIN:VCARD"),valid.replace("\n","\r",1),valid.replace("\n","\r\n",1),
        wire("a,b"),wire("a;b"),wire("a:b"),wire("a/b"),wire("a@b"),wire(r"a\x"),wire("a\\"),wire(r"a\:b"),wire(r"a\@b"),
        wire("a\x00b"),wire("a\x7fb"),wire("a\x80b"),wire("a\x9fb"),wire("a\ufffeb"),wire("a\uffffb"),wire("a\rb"),
        wire("a"*257),wire("\\\\"*257),wire("a"*2048),wire("a","\n",(" ",)),wire("a","\n",(" b",)*17),wire("a","\n",("notfold",)),
        wire("quoted-printable"),wire("QUOTED-PRINTABLE="),wire("quoted-", "\n",(" printable=",)),wire("Quoted-Printable", "\n",(" extra",))]
    return bad
def static_rejects():
    s=repr(wire("Synthetic"))
    return [f"print(R({text!r}).fn.value)\n" for text in malformed()]+[
        "print(R('\\ud800').name)\n",f"d={s}\nprint(R(d).fn.value)\n",f"print(R({s},validate=True).name)\n",
        f"print(R(text={s}).name)\n",f"print(R({wire('Synthetic').encode()!r}).name)\n","print(R(1).name)\n","print(R().name)\n",
        f"c=R({s})\nprint(c.name)\n",f"p=R({s}).fn\nprint(p.value)\n",f"print(R({s}).contents)\n",f"print(R({s}).n.value)\n",
        f"print(R({s}).fn.params)\n",f"print(R({s}).fn.value())\n",f"print(v.readComponents({s}))\n",
        "from vobject import *\nprint(1)\n","from vobject import readOne as print\nprint(1)\n",
        f"R=1\nprint(R({s}).name)\n",f"v=1\nprint(v.readOne({s}).name)\n",f"x=R\nprint(x({s}).name)\n",
        "from vobject import vCard\nprint(1)\n"]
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
    with tempfile.TemporaryDirectory(prefix="aor-vobject-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        for w in wheels:
            with ZipFile(w) as z:
                for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
                z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import vobject,dateutil,six,pytz,tzdata,sys,importlib.metadata as m; assert all(sys.argv[1] in x.__file__ for x in (vobject,dateutil,six,pytz,tzdata)); print(m.version('vobject'),m.version('python-dateutil'),m.version('six'),m.version('pytz'),m.version('tzdata'))",deps],folder,refenv);require(probe)
        assert probe.stdout==b"0.9.12 2.9.0.post0 1.17.0 2026.6 2026.6\n"
        for start in range(0,len(docs),48):
            batch=docs[start:start+48];statements=[]
            for i,text in enumerate(batch):
                f=("R","v.readOne","vobject.readOne","readOne")[i%4]
                if i%7==0:statements.append(f"x={f}({text!r}).fn.value\nprint(x)\nprint(len(x))\nprint(x+'!')\n")
                else:statements.append(f"print({f}({text!r}).fn.value)\n")
                if i%3==0:statements.append(f"print({f}({text!r}).name)\nprint({f}({text!r}).fn.name)\n")
            src.write_text(HEADER+"".join(statements))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_vobject" in rust.read_bytes()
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
        # Exact native module with the repository's real runtime, testing its
        # independent guard on malformed synthetic literals; not user input.
        native=(converter.parent/"native/vobject.rs").read_text()
        runtime=(converter.parent/"runtime.rs").read_text()
        bad=malformed()
        rust.write_text('const PY_SOURCE:&str="direct-vobject";\n'+runtime+"\nmod py_vobject {\n"+native+"\n}\n"+
                        "fn main(){ let args:Vec<String>=std::env::args().collect(); let i:usize=args[1].parse().unwrap(); let s=["+",".join(rustlit(v) for v in bad)+"][i];"+
                        'let _=match args[2].as_str(){"0"=>py_vobject::fn_value(s,(1,1)),"1"=>py_vobject::name(s,(1,1)),_=>py_vobject::fn_name(s,(1,1))};}')
        for flags in ([],["-O"]):
            built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
            for i,text in enumerate(bad):
                for method in range(3):
                    got=run([exe,str(i),str(method)],folder,env|{"PATH":""})
                    assert got.returncode and not got.stdout and b"ValueError: vobject outside bounded synthetic vCard FN grammar" in got.stderr,(i,method,text,got.stderr)
                    runtime_count+=1
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for h in HEADER.splitlines():
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_vobject" not in b.stdout
    print(f"PASS vobject: {len(docs)} valid synthetic vCards, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {runtime_count} direct native malformed rejects, {static_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
