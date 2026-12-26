"""Pinned lxml 6.1.1 bounded XML projections vs actual native programs."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN='54a7f95e4de5fb94e2f9f4b9055c6ba33bf3d628fd77a1d647c5923caa2cdcdc'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import lxml.etree\nimport lxml.etree as E\nfrom lxml import etree as X\nfrom lxml.etree import fromstring as f\n'

def docs():
    yield from ('<x/>','<x></x>','\t\r\n <x />\n\t','<A.0-x_ a="\t\r\n"> Hi </A.0-x_>',
                '<root>Привет 🐈<x>ignored</x>tail</root>','<r><x/>tail</r>','<r>first<x/>after<y/>last</r>',
                '<r>\r\r\n\t\n</r>','<x a = "a\'b" b=\'a"b\' ></x >','<r>\ufeff\u0085\u2028\u2029\uFFFD\U0010ffff</r>',
                '<'+'A'*128+'/>','<r '+' '.join(f'a{i}="z"' for i in range(32))+'/>',
                '<a>'*31+'<b/>'+'</a>'*31,'<a>'+'<b/>'*4095+'</a>',
                '<a>'+'x'*65529+'</a>','<a>'+('ё'*32764)+'x'+'</a>')
    rng=random.Random(1692026)
    names=['a','b','_root','a-b.x','Z0','a1','xml']
    text=['','abc','Привет','😀',' \r\n\t','\n','a > b','a\'b"c','a[[]]b','\u0085\u2028','море🌊']
    def elem(depth=1):
        name=rng.choice(names)
        attrs=''.join(' '+x+' = "'+rng.choice(['','a\'b','\t\r\n𐀀','a > b'])+'"' for x in rng.sample(names,rng.randrange(5)))
        if rng.randrange(4)==0:
            return '<'+name+attrs+' />'
        body=rng.choice(text)
        if depth<5:
            for _ in range(rng.randrange(3)):
                body+=elem(depth+1)+rng.choice(text)
        return '<'+name+attrs+'>'+body+'</'+name+(' ' if rng.randrange(2) else '')+'>'
    for i in range(650):
        val=rng.choice([' ','','\t\r\n'])+elem()+rng.choice(['','\r\n'])
        yield val.encode() if i%2 else val

def atomic_statements():
    vals=['f().tag','f("<a/>",None).text','f(text="<a/>").tag','f("<a/>",parser=None).tag','f("<a/>",base_url="x").tag',
          'f(*["<a/>"]).tag','f("<a/>")','f("<a/>").attrib','f("<a/>").findtext("a")','f("<a/>").get("a")',
          'f(open("MUST_NOT_EXIST","w")).tag','f("<a/>"+"").tag','f(1).text','f(None).tag','f(b"\\xff").tag',
          'f("<x>\\ud800</x>").text','f("<x>\\x00</x>").tag','f("<x>\\ufffe</x>").tag',
          'f("\\ufeff<x/>").tag','f("<?xml version=\'1.0\'?><x/>").tag','f("<!DOCTYPE x><x/>").tag',
          'f("<!DOCTYPE x SYSTEM \'file:///MUST_NOT_EXIST\'><x/>").tag','f("<x>&amp;</x>").text',
          'f("<x>&#x41;</x>").tag','f("<x><!--comment--></x>").text','f("<x><?p q?></x>").tag','f("<x><![CDATA[t]]></x>").text',
          'f('+repr('<a>'+'x'*65530+'</a>')+').tag',
          'X.parse("MUST_NOT_EXIST")','X.XMLParser()','X.fromstring("<a/>").xpath(".")',
          'from lxml.etree import *','from lxml import fromstring','from lxml.etree import parse','import lxml',
          'import lxml.etree as print','from lxml import etree as __builtins__','f=1','E=1']
    return vals

def runtime_docs():
    yield from ('',' ','<a>','<a></b>','<>','<a><b></a>','<a></a><b/>','<a/>tail','tail<a/>','<a:a/>',
                '<a xmlns="urn:x"/>','<a xmlns:x="urn:x"/>','<a><a xmlns="urn:x"/></a>','<a a="b" a="c"/>',
                '<a a=b/>','<a a="x"b="y"/>','<a a="<"/>','<a a="not closed/>','<a>]]></a>','<a></a x>',
                '<a/ >','< a/>','<-a/>','<é/>','<a\u00a0/>','<'+'A'*129+'/>',
                '<r '+' '.join(f'a{i}="z"' for i in range(33))+'/>',
                '<a>'*32+'<b/>'+'</a>'*32,'<a>'+'<b/>'*4096+'</a>')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();wheel=args.reference.resolve();assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    sha=hashlib.sha256();count=compiles=bad=atomics=0
    with tempfile.TemporaryDirectory(prefix='aor-lxml-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        with zipfile.ZipFile(wheel) as z:
            for n in z.namelist():
                if n.startswith('lxml/') and not n.endswith('/'):
                    assert '..' not in Path(n).parts and not Path(n).is_absolute();z.extract(n,ref)
        refenv=env|{"PYTHONPATH":str(ref)}
        def run(argv,e=env):
            return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
        def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
        probe=run([sys.executable,'-S','-c',"import lxml, lxml.etree,sys; print(lxml.__version__); assert sys.argv[1] in lxml.etree.__file__",ref],refenv)
        require(probe);assert probe.stdout==b'6.1.1\n'
        values=list(docs())
        for start in range(0,len(values),24):
            snippets=[]
            for j,d in enumerate(values[start:start+24]):
                call=['lxml.etree.fromstring','E.fromstring','X.fromstring','f'][j%4]
                snippets.extend([f'print({call}({d!r}).tag)',f'print({call}({d!r}).text)',f'print({call}({d!r}).text is None)'])
            src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_lxml' in rust.read_bytes()
            src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout
                sha.update(got.stdout);compiles+=1
            count+=len(values[start:start+24])
        # These are deliberately unsupported or malformed documents. Do not
        # hand them to libxml2 or emulate its syntax diagnostics.
        for value in runtime_docs():
            src.write_text(HEADER+f'print(f({value!r}).tag)\n')
            require(run([sys.executable,converter,src,'-o',rust]))
            src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                r=run([exe],env|{'PATH':''})
                assert r.returncode==1 and not r.stdout and b'lxml subset XML error' in r.stderr,(value[:100],r.returncode,r.stderr)
                bad+=1
        for line in atomic_statements():
            src.write_text(HEADER+line+'\n')
            for mode in ('stdout','new','existing'):
                rust.unlink(missing_ok=True)
                if mode=='existing':rust.write_bytes(b'old')
                r=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])])
                assert r.returncode!=0 and not r.stdout and b'input.py:5:' in r.stderr,(line[:100],r.returncode,r.stderr)
                assert rust.read_bytes()==b'old' if mode=='existing' else not rust.exists()
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomics+=1
        src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
        for decl in ('import lxml.etree\n','import lxml.etree as E\n','from lxml import etree\n','from lxml.etree import fromstring\n'):
            src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got)
            assert got.stdout==plain.stdout and b'mod py_lxml' not in got.stdout
    print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {bad} native structural failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
