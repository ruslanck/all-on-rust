"""Pinned striprtf bounded ASCII grammar versus actual compiled Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PIN="striprtf-0.0.35-py3-none-any.whl"
SHA="2c8e207f47c9de355374d604167b17c99a06eb4d238e07cfba772f8669db60e4"
ROOT=Path(__file__).resolve().parents[1]
HEADER="from striprtf.striprtf import rtf_to_text as R\nimport striprtf.striprtf as r\nfrom striprtf import striprtf as rr\nimport striprtf.striprtf\n"
RTF_HEADER="{\\rtf1\\ansi "
CONTROLS=("par","line","tab","b","b0","b1","i","i0","i1","ul","ulnone","plain")
MARKERS=("\\pict","\\bin","\\fonttbl","\\field")
def doc(body):return RTF_HEADER+body+"}"
def admitted_raw(source):return not any(marker in source.lower() for marker in MARKERS)
def cases():
    yield from map(doc,[""," ","  ","a  b","Hello {\\b world}\\par next\\tab item","\\{braces\\} \\\\","{a{b}c}d","{\\b a}b","\\par!","\\par 1","\\b1!","\\b0","\\b  x","\\par-","\\b1-2","\\b+1","\\b1x","\\i0y","\\\\hello","\\\\example","\\\\b", "pict bin fonttbl field"])
    alphabet="".join(chr(i) for i in range(32,127) if chr(i) not in "\\{}")
    yield from map(doc,alphabet)
    yield doc(alphabet)
    for word in CONTROLS:
        for ending in (""," ","  x","!","-","_","{a}",r"\{",r"\\"):
            yield doc("a\\"+word+ending)
    for word in ("b0","b1","i0","i1"):
        for end in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ":
            yield doc("\\"+word+end)
    for depth in range(16):
        yield doc("{"*depth+"a"+"}"*depth)
        yield doc("{"*depth+"\\par"+"}"*depth)
    yield doc("x"*(4096-len(RTF_HEADER)-1))
    yield doc(" "*(4096-len(RTF_HEADER)-1))
    rng=random.Random(2102026)
    atoms=["abc","  ","a-b","0","_","<script>","!","?","\\{","\\}","\\\\"]+["\\"+word+" " for word in CONTROLS]
    def group(depth=0):
        chunks=[]
        for _ in range(rng.randrange(1,12)):
            if depth<3 and rng.randrange(5)==0:chunks.append("{"+group(depth+1)+"}")
            else:chunks.append(rng.choice(atoms))
        return "".join(chunks)
    for _ in range(1024):
        source=doc(group())
        if admitted_raw(source):yield source
def runtime_rejects():
    return ["x","{}",r"{\rtf1\ansi}",r"{\rtf2\ansi x}",r"{\rtf1\ansi x"," "+doc("a"),doc("a")+" ",doc("a")+"}",
            doc("{"),doc("}"),doc("{"*16+"x"+"}"*16),doc("\\"),doc(r"\~"),doc(r"\'41"),
            doc(r"\ansicpg1252"),doc(r"\u65"),doc(r"\uc1"),doc(r"\PAR"),doc(r"\par0"),doc(r"\par123"),
            doc(r"\b01"),doc(r"\i2"),doc(r"\b-1"),doc(r"\par-1"),doc(r"\parx"),doc(r"\foo"),
            doc(r"\object"),doc(r"\pict"),doc(r"\bin0"),doc(r"\fonttbl"),doc(r"\field"),doc(r"\*"),
            doc(r"\\pict"),doc(r"\\bin"),doc(r"\\fonttbl"),doc(r"\\field"),doc(r"\\PICT"),doc(r"\\BIN"),
            doc(r"\\FONTtbl"),doc(r"\\FIELD"),doc(r"\\pict \\bin0 X"),doc(r"{\b a}{\object b}"),
            doc(r"\rtf1"),doc(r"\ansi"),doc(r"\ul0"),doc(r"\plain1")]
def static_rejects():
    good=repr(doc("hello"))
    return ["v="+good+"\nprint(R(v))\n","print(R(bytes()))\n","print(R(b'abc'))\n","print(R(1))\n","print(R(None))\n",
            "print(R())\n","print(R("+good+",'cp1252'))\n","print(R(text="+good+"))\n","print(R("+good+",encoding='cp1252'))\n",
            "print(R("+good+",errors='ignore'))\n","print(R(*["+good+"]))\n","print(R(''))\n","print(R('x'*2))\n",
            "print(R("+repr(doc("é"))+"))\n","print(R("+repr(doc("\n"))+"))\n","print(R("+repr(doc("\t"))+"))\n",
            "print(R("+repr(doc("\x00"))+"))\n","print(R("+repr(doc("\x7f"))+"))\n","print(R('\\ud800'))\n",
            "print(R("+repr("x"*4097)+"))\n","print(r.unknown("+good+"))\n","import striprtf as bad\nprint(bad.rtf_to_text("+good+"))\n",
            "from striprtf import rtf_to_text\nprint(rtf_to_text("+good+"))\n","from striprtf.striprtf import rtf_to_text as print\nprint("+good+")\n",
            "from striprtf.striprtf import *\nprint(R("+good+"))\n","R=1\nprint(R("+good+"))\n","r=1\nprint(r.rtf_to_text("+good+"))\n",
            "x=R\nprint(x("+good+"))\n","print(R.__call__("+good+"))\n"]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    w=a.reference.resolve()
    if w.is_dir():w=w/PIN
    assert hashlib.sha256(w.read_bytes()).hexdigest()==SHA,w
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=static_count=runtime_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-striprtf-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        with ZipFile(w) as z:
            for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
            z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import striprtf.striprtf as m,sys,importlib.metadata; assert sys.argv[1] in m.__file__; print(importlib.metadata.version('striprtf'))",deps],folder,refenv);require(probe);assert probe.stdout==b"0.0.35\n"
        for start in range(0,len(docs),64):
            batch=docs[start:start+64];statements=[]
            for i,text in enumerate(batch):
                assert admitted_raw(text) and 1<=len(text)<=4096 and text.isascii()
                f=("R","r.rtf_to_text","rr.rtf_to_text","striprtf.striprtf.rtf_to_text")[i%4]
                if i%7==0:statements.append(f"v={f}({text!r})\nprint(v)\nprint(len(v))\nprint(v+'!')\n")
                else:statements.append(f"print({f}({text!r}))\n")
            src.write_text(HEADER+"".join(statements))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_striprtf" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout==want.stdout,(start,flags,got.stdout[-200:],want.stdout[-200:])
                sha.update(got.stdout);total+=len(got.stdout);runs+=1
        for bad in runtime_rejects():
            assert 1<=len(bad)<=4096 and all(32<=ord(c)<=126 for c in bad)
            src.write_text(HEADER+f"print('before')\nprint(R({bad!r}))\nprint('after')\n")
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""})
                assert got.returncode and got.stdout==b"before\n" and b"ValueError: striprtf source outside bounded ASCII RTF grammar" in got.stderr and b"input.py:6:" in got.stderr,(bad,got.stdout,got.stderr)
                runtime_count+=1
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
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for h in HEADER.splitlines():
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_striprtf" not in b.stdout
    print(f"PASS striprtf: {len(docs)} valid synthetic RTF, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {runtime_count} runtime rejects, {static_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
