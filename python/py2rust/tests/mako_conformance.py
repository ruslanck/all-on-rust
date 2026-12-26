"""Pinned Mako 1.4.3 safe synthetic plain substitution vs actual Rust."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={
 "mako-1.4.3-py3-none-any.whl":"723296007c870bfd6b3f0c3230dba7198096e5269297ebf5e4eff9e7ffa39d4f",
 "markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl":"8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581",
}
ROOT=Path(__file__).resolve().parents[1]
HEADER="from mako.template import Template as T\nimport mako.template as mt\nimport mako.template\nfrom mako import template as other\n"
CALLS=("T","mt.Template","mako.template.Template","other.Template")
TOKEN="${name}"
def safe_template(s):
    # Every reference template is constructed from this bounded safe grammar.
    # No arbitrary user text, code syntax, directives or filters executes.
    return (len(s.encode())<=65536 and s.count(TOKEN)<=256
            and all(c not in "<>#%\\${}" and (not (ord(c)<32 or 127<=ord(c)<=159) or c in "\t\r\n")
                    for c in s.replace(TOKEN,"")))
def docs():
    yield from [
        ("",""),("plain","<>&\"\x00😀"),("\ufeff\t x\r\n",""),("\r\n ${name}\r","X\x00\r\n"),
        ("Hello ${name}!",'x <&> "\' ${name} <% code %>'),("${name}${name}","😀"),("${name}","\ufeff\u0080\ud7ff\uffff\U0010ffff"),
        ("\ufeff${name}\u2028\r\n","é"),("X\r\n\r\t\nY","unused"),("A"*65536,""),("🦀"*16384,""),
        (TOKEN,"x"*65536),(TOKEN,"é"*32768),(TOKEN,"😀"*16384),(TOKEN*256,"Z"),
        (TOKEN*16,"x"*65536),(TOKEN*16,"é"*32768),
        ("x"*(65536-len(TOKEN))+TOKEN,""),
    ]
    rng=random.Random(1822026)
    src_atoms=["a","Я","🦀","é","e\u0301","\r","\r\n","\t","\n"," ","&","'","\"","!","?","=","+","-",";",":","/","@","\uffff","\U0010ffff","\u2028","\u2029","\ufeff",TOKEN]
    val_atoms=src_atoms+["\x00","\x01","\x7f","\x80","\x85","\u00a0","<","<>","%","#","\\","$","{","}","<% bad %>","\n% if 0:"]
    for i in range(430):
        source="".join(rng.choices(src_atoms,k=rng.randrange(0,40)))
        val="".join(rng.choices(val_atoms,k=rng.randrange(0,25)))
        assert safe_template(source)
        yield source,val

def statement(source,name,i,measure=False):
    assert safe_template(source)
    expr=f"{CALLS[i%4]}({source!r}).render(name=value())"
    # Large results are still computed, but compare length rather than
    # printing MiB of repeated text. Small results exact bytes.
    if measure or len(source.encode())+source.count(TOKEN)*len(name.encode())>4096:
        expr="len("+expr+")"
    return f"x={name!r}\nprint({expr})"

def success_source(cases):
    # Pass value through a typed function, observing exactly-once calls.
    # User-controlled templates are never supplied to reference execution.
    return HEADER+'def value(x: str) -> str:\n    print("once")\n    return x\n'+''.join(
        statement(s,n,i).replace("name=value()","name=value(x)")+"\n"
        for i,(s,n) in enumerate(cases))

def rejects():
    out=[
       "T()","T('x')","T('x').render()","T('x').render('y')","T('x').render(name='y',other='z')",
       "T('x',strict_undefined=True).render(name='y')","T(text='x').render(name='y')",
       "T(b'x').render(name='y')","T('x').render(name=2)","T('x').render(name=None)",
       "T('x').render(**{'name':'y'})","T(*['x']).render(name='y')",
       "T('x').render(name=open('MUST_NOT_EXIST','w'))","T('x').render_unicode(name='y')",
       "x='x'\nT(x).render(name='y')","obj=T('x')\nobj.render(name='y')",
       "from mako import Template","from mako import *","from mako.template import *",
       "from mako.template import Context","import mako","import mako.lookup",
       "import mako.template as print","from mako.template import Template as __builtins__",
       "T=2","mt=2","mako=2","other=2",
    ]
    # Invalid syntax is tested ONLY with the non-executing transpiler:
    # these strings are never passed to Mako.
    for bad in (
       "${other}","${ name }","${name.upper()}","${name|h}","${name+x}","${name[0]}",
       "${__import__('os')}", "${open('MUST_NOT_EXIST','w')}", "<% x=42 %>",
       "<%! import os %>", "<%include file='not-read'/>","<%def name='x()'>x</%def>",
       "% if True:\ntext\n% endif","## comment","<%text>${name}</%text>","<tag>",
       "x<y","x>y","foo#bar","50%","x\\y","x\\\ny","x$","x{","x}","${name",
       "${name}}","${name}${","${name}\x00","x\x01","x\x0b","x\x7f","x\x80","x\ud800",
       "a"*65537,"😀"*16385,TOKEN*257
    ):
        out.append(f"T({bad!r}).render(name='x')")
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True,help="Directory with two pinned wheels")
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args();ref=args.reference.resolve();wheels=[ref/name for name in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(args.rustc);assert rustc;converter=args.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    cases=list(docs());total=runs=reject_count=cap_runs=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-mako-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        deps.mkdir()
        # The pinned MarkupSafe native-extension wheel needs extraction; only
        # hash-verified official archive members with safe relative paths.
        with ZipFile(wheels[1]) as z:
            for n in z.namelist():
                assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
            z.extractall(deps)
        refenv=env|{"PYTHONPATH":os.pathsep.join((str(wheels[0]),str(deps)))}
        probe=run([sys.executable,"-S","-c","import mako,markupsafe,importlib.metadata as m,sys; print(m.version('Mako'),m.version('MarkupSafe')); assert sys.argv[1] in mako.__file__ and sys.argv[2] in markupsafe.__file__",wheels[0],deps],folder,refenv);require(probe);assert probe.stdout==b"1.4.3 3.0.4\n"
        for start in range(0,len(cases),24):
            src.write_text(success_source(cases[start:start+24]))
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_mako" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==want.stdout and not got.stderr,(start,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for template,name,error in (
            ("x","a"*65537,b"mako name exceeds 65536 UTF-8 bytes"),
            (TOKEN,"😀"*16385,b"mako name exceeds 65536 UTF-8 bytes"),
            (TOKEN*16+"x","x"*65536,b"mako result exceeds 1048576 UTF-8 bytes"),
            (TOKEN*17,"é"*32768,b"mako result exceeds 1048576 UTF-8 bytes"),
        ):
            src.write_text(success_source([(template,name)]))
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""})
                assert got.returncode==1 and got.stdout==b"once\n" and got.stderr.rstrip().endswith(error),(got.stdout,got.stderr)
                cap_runs+=1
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
        for header in ("from mako.template import Template\n","from mako.template import Template as TT\n","import mako.template as m\n","import mako.template\n","from mako import template\n","from mako import template as t\n"):
            src.write_text(header+"print(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_mako" not in b.stdout
    print(f"PASS mako: {len(cases)} safe reference templates, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {cap_runs} cap binaries, {reject_count} atomic rejects, 6 inert imports")
if __name__=="__main__":main()
