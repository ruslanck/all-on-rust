"""Pinned defusedxml 0.7.1 ordinary XML subset vs compiled independent Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import defusedxml.ElementTree\nimport defusedxml.ElementTree as ET\nfrom defusedxml import ElementTree as EL\nfrom defusedxml.ElementTree import fromstring as p\n"
NAMES=["a","A","_","x-x","x0","xmlns_","name","_9","z"*128]
TEXT=[""," ","\t\n\r\r\n","'\"","> >","Русский🦀é", "\u2028\u2029\u0085\u007f","\ud7ff\ue000\ufffd\U0010ffff"," ]]> ".replace("]]>","] ]>"),"x\r\ny","\ufeff","e\u0301"]
def docs():
    yield from [
        ("<a/>","x"),("<a></a>","x"),("<a><b/>tail</a>","missing"),
        ("\r\n <root id='a\r\n\tb' q=\"'\" >Ё🦀<c/>tail</root >\r\n","id"),
        ("<x k=''>\n\r</x>","k"),
        ("<a><b q='v'>text</b></a>","q"),
        ("<a v='x>y' />","v"),
        ("<a>"+"<x>"*31+"</x>"*31+"</a>","none"),
        ("<a>"+"<x/>"*4095+"</a>","none"),
        ("<a "+" ".join(f'k{i}="v{i}"' for i in range(32))+"/>","k31"),
        ("<a>"+"x"*65529+"</a>","none"),
        ("<a>"+'é'*32764+"x</a>","none"),
        ("<a "+'k'*128+'="hello"/>','k'*128),
    ]
    rng=random.Random(1682026)
    def element(depth,force_attrs=False):
        name=rng.choice(NAMES)
        attrs=rng.sample(NAMES,rng.randrange(1 if force_attrs else 0,5))
        start="<"+name
        for key in attrs:
            quote=rng.choice(["'",'"'])
            val=rng.choice(TEXT).replace(quote,"q")
            start+=rng.choice([" ","\t","\r\n","\r"])+key+rng.choice(["="," = ","\t=\n"])+quote+val+quote
        if rng.randrange(4)==0:
            return start+rng.choice([""," ","\t","\r\n"])+"/>",attrs
        body=rng.choice(TEXT)
        if depth<4:
            for j in range(rng.randrange(4)):
                body+=element(depth+1)[0]+rng.choice(TEXT)
        return start+rng.choice([""," ","\r\n"])+">"+body+"</"+name+rng.choice([""," ","\n"])+">",attrs
    for i in range(430):
        doc,attrs=element(1,True)
        doc=rng.choice(["","\n ","\r\n","\t"])+doc+rng.choice(["","\n ","\r"])
        yield doc,rng.choice(attrs+["missing"])
def fixture(rows,offset=0):
    out=[]
    names=["defusedxml.ElementTree.fromstring","ET.fromstring","EL.fromstring","p"]
    for i,(doc,key) in enumerate(rows):
        call=f"{names[(i+offset)%4]}({doc!r}"+(",forbid_dtd=True" if (i+offset)%3 else "")+")"
        out.append(f"print({call}.tag, {call}.text, {call}.get({key!r}), {call}.text is None, {call}.get({key!r}) is None)")
        if (i+offset)%10==0:
            out.append(f"print(bool({call}.text), {call}.get({key!r}) == '', {call}.text != 'none')")
    return HEADER+'\n'.join(out)+'\n'
def rejects():
    x=[
        '', ' ', 'x<a/>','<a/>x','<a/><b/>','<a>','<a></b>','<a><b/></B>','<a x=a/>',
        '<a x="a" x="b"/>','<a x="a"y="b"/>','<a x="<"/>','<a x="v>','<a x/>','<a/ >',
        '<a:b/>','<a xmlns="urn:x"/>','<a xmlns:x="urn:x"/>','<x:include href="file:///not-read"/>',
        '<!DOCTYPE a><a/>','<!DOCTYPE a [<!ENTITY x "lit">]><a/>',
        '<!DOCTYPE a SYSTEM "file:///not-read"><a/>','<?xml version="1.0"?><a/>',
        '<?x a?><a/>','<a><!--hello--></a>','<a><![CDATA[x]]></a>','<a/><!--x-->','<a><!x></a>',
        '<a>&amp;</a>','<a v="&lt;"/>','<a>&#9;</a>','<a>&x;</a>',
        '<a>]]></a>','<a>\0</a>','<a>\ud800</a>','<a>\ufffe</a>','<a>\x01</a>',
        '<a>\r</a>\u0085','<é/>','<a.b/>','<1a/>','<'+('a'*129)+'/>',
        '<a>'+'<b>'*32+'</b>'*32+'</a>','<a>'+'<b/>'*4096+'</a>',
        '<a '+' '.join(f'k{i}="v"' for i in range(33))+'/>',
        '<a>'+'x'*65530+'</a>','<a>'+'é'*32765+'</a>',
    ]
    out=[f"p({d!r}).tag" for d in x]
    out += [
        'p("<a/>")','x=p("<a/>")','p("<a/>").attrib','p("<a/>").findtext("x")',
        'p("<a/>").get("x", "d")','p("<a/>").get(key="x")','p("<a/>").get("x:y")',
        'p("<a/>").get("")','p("<a/>").get(None)','p("<a/>").text= "x"',
        'p("<a/>",forbid_dtd=False).tag','p("<a/>",forbid_external=True).tag',
        'p("<a/>",forbid_entities=True).tag','p("<a/>",forbid_dtd=1).tag',
        'p("<a/>",forbid_dtd=ok()).tag','p("<a/>", **{}).tag','p(text="<a/>").tag',
        'p().tag','p(*["<a/>"]).tag','p(b"<a/>").tag','p("<a/>",1).tag',
        'x="<a/>"\np(x).tag','p(open("MUST_NOT_EXIST","w")).tag',
        'from defusedxml.ElementTree import parse','from defusedxml import *','from defusedxml.ElementTree import *',
        'import defusedxml','import defusedxml.ElementTree as print','from defusedxml.ElementTree import fromstring as __builtins__',
        'p=2','ET=2','EL=2','defusedxml=2','p("<a/>").tail','p("<a/>").get(k)',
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
    all_docs=list(docs());total=runs=atomic=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-defusedxml-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import defusedxml,sys; print(defusedxml.__version__); assert sys.argv[1] in defusedxml.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'0.7.1\n'
        # Cap each emitted source batch including repeated projection calls.
        offset=0
        while offset<len(all_docs):
            count=1 if len(all_docs[offset][0])>10000 else 12
            batch=all_docs[offset:offset+count]
            src.write_text(fixture(batch,offset),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_defusedxml' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(offset,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
            offset+=len(batch)
        for stmt in rejects():
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt[:200],arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomic+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in HEADER.splitlines():
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_defusedxml' not in b.stdout
    print(f'PASS defusedxml: {len(all_docs)} reference XML documents, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
