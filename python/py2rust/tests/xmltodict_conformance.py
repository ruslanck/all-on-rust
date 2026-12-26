"""Pinned xmltodict 1.1.1 single-element XML projections vs actual native Rust."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="6bf5d7f787c3faa3d6925421162bc403bc8bc8294a915cbf710b23f3b7beed96"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import xmltodict as x\nfrom xmltodict import parse as p\n"

def docs():
    yield from [
        ("<a/>","a",None), ("<a></a>","a",None), ("<a> \t\r\n\x85\u3000 </a>","a",None),
        ("<a> я🦀 &amp;lt; </a>","a",None),("<a>&lt;&gt;&quot;&apos;&amp;</a>","a",None),
        ("\r\n<a>first\r\nsecond\rthird\t</a>\n","a",None),
        ('<r a="  \t\r\nx\r y  "> text </r>',"r","@a"),
        ('<r a="  \t\r\nx\r y  "> text </r>',"r","#text"),
        ('<root-name.other _abc0 = \'&amp;lt; \t &quot;\' />',"root-name.other","@_abc0"),
        ('<a a="" b="a">  </a>',"a","@a"),
        ('<a a="x" b="y">&lt;value&gt;</a>',"a","#text"),
        ('<a a="x"></a >',"a","@a"),
        ('<a>\u200b\ufeff\ufffd\U0010ffff</a>',"a",None),
        ('<a>'+'x'*4089+'</a>',"a",None),
        ('<'+'a'*128+'/>','a'*128,None),
        ("<a "+" ".join(f'k{i}="v{i}"' for i in range(32))+" />","a","@k31"),
    ]
    rng=random.Random(1672026)
    names=["a","root","_name","a.b","a-b","a2","ABC","xml"]
    atoms=["a","Я","🦀","\u0085","\u2000","\u200a","\u200b","\u2028","\u2029","\u202f","\u205f","\u3000",
           "\r","\r\n","\t","\n"," ","&amp;","&lt;","&gt;","&quot;","&apos;","&amp;lt;","\ufffd","\U0010ffff","e\u0301","\ufeff"]
    for i in range(500):
        name=rng.choice(names); attrs=[]
        for j in range(rng.randrange(5)):
            val="".join(rng.choices(atoms,k=rng.randrange(20)))
            q=rng.choice(["'",'"'])
            attrs.append((f"k{j}",q,val))
        tail="".join(rng.choices(atoms,k=rng.randrange(22)))
        sep=rng.choice([" ","\t","\r\n"])
        st="<"+name+"".join(sep+k+rng.choice(["="," = ","\t=\n"])+q+v+q for k,q,v in attrs)
        if i%7:
            doc=st+">"+tail+"</"+name+rng.choice(["",sep])+">"
        else:
            doc=st+rng.choice([""," "])+"/>"
        if attrs:
            for k,_,_ in attrs:
                yield doc,name,"@"+k
        else:
            yield doc,name,None
        if attrs and i%7 and tail.strip():
            # Only include #text when a clearly non-whitespace literal token
            # is present; entity decoding cannot create whitespace here.
            yield doc,name,"#text"

def statement(doc,root,field,call="p"):
    return f"print({call}({doc!r})[{root!r}]"+(f"[{field!r}]" if field is not None else "")+")"

def rejected():
    ops=['p()', 'p(1)["a"]','p(b"<a/>")["a"]','p("<a/>",1)["a"]','p("<a/>",strip_whitespace=False)["a"]',
         'p(xml_input="<a/>")["a"]','p(*["<a/>"])["a"]','p("<a/>")','p("<a/>")["bad"]','p("<a/>")[1]',
         'p("<a/>")["a"]["#text"]','p("<a a=\\\"x\\\"/>")["a"]','p("<a a=\\\"x\\\"/>")["a"]["@b"]',
         'p("<a a=\\\"x\\\"/>")["a"]["#text"]','p("<a>hi</a>")["a"]["@a"]',
         's="<a/>"\np(s)["a"]','k="a"\np("<a/>")[k]','k="@a"\np(\'<a a="x"/>\')["a"][k]',
         'p(open("MUST_NOT_EXIST","w"))["a"]','x.unparse({})','from xmltodict import *','from xmltodict import unparse',
         'import xmltodict as print','from xmltodict import parse as __builtins__','p=2','x=2']
    for xml in (
        "", " ", "plain", "<a", "<a>", "<a />x", "<a>text", "<a>text</A>", "<a></a></b>", "<a/><b/>",
        "<a><b/></a>", "<a>before<b>nested</b>after</a>", "<a><a/></a>", "<a>1<2</a>",
        '<?xml version="1.0"?><a/>','<!DOCTYPE a><a/>','<!DOCTYPE a [<!ENTITY z "x">]><a>&z;</a>',
        '<!DOCTYPE a SYSTEM "unread-file"><a/>','<a><!--comment--></a>','<a><![CDATA[x]]></a>',
        '<a><?p value?></a>','<!--x--><a/>','<a xmlns="urn:x"/>','<a x:y="1"/>','<x:a/>',
        '<a xmlns:x="urn:x"/>','<xmlns/>','<a>]]></a>','<a>&#9;</a>','<a>&#x41;</a>','<a>&unknown;</a>',
        '<a>&amp</a>','<a>&</a>','<a>&LT;</a>','<a a="&unknown;"/>','<a a="<"/>','<a a=x/>',
        '<a a="x"a="y"/>','<a a="x" a="y"/>','<a a/>','<a a="x\'/>',
        '<a a="x" / >','<a / >','< a/>','<a>\x00</a>','<a>\ud800</a>','<a>\ufffe</a>',
        '<a>\uffff</a>','<a>\x1c</a>','<a>'+'x'*4090+'</a>', '<'+'a'*129+'/>',
        "<a "+" ".join(f'k{i}="v"' for i in range(33))+"/>",'<a>text</ a>',
        '<a a="x"/>\ufeff','\ufeff<a/>','<é/>','<a a="x">\x01</a>'
    ):
        ops.append(f"p({xml!r})['a']")
    return ops

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--reference",type=Path,required=True)
    ap.add_argument("--rustc",default="rustc");ap.add_argument("--converter",type=Path,default=ROOT/"py2rust.py")
    args=ap.parse_args();wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    cases=list(docs());total=runs=rejects=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-xmltodict-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,"-S","-c","import xmltodict,importlib.metadata,sys; print(importlib.metadata.version('xmltodict')); assert sys.argv[1] in xmltodict.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b"1.1.1\n"
        for start in range(0,len(cases),48):
            source=HEADER+"\n".join(statement(*d,call="p" if i%2 else "x.parse") for i,d in enumerate(cases[start:start+48]))+"\n"
            src.write_text(source)
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_xmltodict" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==want.stdout and not got.stderr,(start,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for stmt in rejected():
            src.write_text(HEADER+stmt+"\n")
            for mode in ("stdout","absent","existing"):
                rust.unlink(missing_ok=True)
                if mode=="existing":rust.write_bytes(b"UNCHANGED")
                got=run([sys.executable,converter,src,*([] if mode=="stdout" else ["-o",rust])],folder)
                assert got.returncode and not got.stdout and b"Traceback" not in got.stderr,(stmt,mode,got.stdout,got.stderr)
                if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
                else:assert not rust.exists()
                assert not (folder/"MUST_NOT_EXIST").exists()
                rejects+=1
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for header in ("import xmltodict\n","import xmltodict as X\n","from xmltodict import parse\n","from xmltodict import parse as P\n"):
            src.write_text(header+"print(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_xmltodict" not in b.stdout
    print(f"PASS xmltodict: {len(cases)} reference projections, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, 4 inert imports")

if __name__=="__main__":main()
