"""Pinned html5lib 1.1 + six 1.17.0 + webencodings 0.6.1 flat-fragment parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
    'html5lib':'0d78f8fde1c230e99fe37986a60526d7049ed4bf8a9fadbad5f00e22e58e041d',
    'six':'4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274',
    'webencodings':'7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b',
}
ROOT=Path(__file__).resolve().parents[1]
HEADER='import html5lib\nimport html5lib as H\nfrom html5lib import parseFragment as f\n'

def docs():
    # tuple(document, expected direct child count); shape is fixed by the
    # grammar, not by the tested Rust parser.
    yield from (('',0),('only text',0),('\ufeff\r\n\t raw > text',0),
                ('<span></span>',1),('pre <div>One</div> tail <SPAN></SPAN>',2),
                ('<B >Привет\r\n</b > raw text',1),('<div></div><b>X</B>',2),
                ('<div>\ufeff\u0085\U0010ffff</div>',1),('<b> </b><i>x</i>',2),
                ('<P>\r\r\n\t</p>\r\n<span>\n</span>',2),
                ('<div>\U00010000\u2028\u2029\ufffd</div>',1),
                ('<b>]]> > test</b>',1),('<b></b>'*4096,4096),
                ('<b>'+'x'*65529+'</b>',1),('<b>'+('ё'*32764)+'x'+'</b>',1))
    rng=random.Random(1722026)
    names=['div','span','p','b','i','em','strong','u']
    texts=['','abc','Привет','😀',' \r\n\t','\n','a > b','a\'b"c','a[[]]b','\u0085\u2028','море🌊','\ufeff','\U0010ffff']
    def mixed(s):
        return ''.join(c.upper() if rng.randrange(2) else c for c in s)
    for i in range(650):
        count=rng.randrange(9)
        out=rng.choice(texts)
        for _ in range(count):
            name=rng.choice(names)
            out+='<'+mixed(name)+rng.choice(['',' ','\r\n','\t'])+'>'+rng.choice(texts)+'</'+mixed(name)+rng.choice(['',' ','\t'])+'>'+rng.choice(texts)
        yield out,count

def atomic_statements():
    return [
        'f()[0].tag','f(1)[0].tag','f(b"<p></p>")[0].tag','f("<p></p>",False)[0].tag',
        'f("<p></p>",namespaceHTMLElements=1)[0].tag',
        'f("<p></p>",namespaceHTMLElements=None)[0].tag',
        'f("<p></p>",container="p")[0].tag','f("<p></p>",treebuilder="dom")[0].tag',
        'f("<p></p>",encoding="utf-8")[0].tag','f("<p></p>",**{})[0].tag',
        'f(*["<p></p>"])[0].tag','f("<p></p>")[1+1].tag','f("<p></p>")[True].tag',
        'f("<p></p>")[4097].tag','f("<p></p>")[-4097].tag','f("<p></p>")[:].tag',
        'f("<p></p>")["0"].tag','f("<p></p>")[0].attrib','f("<p></p>")[0].tail',
        'f("<p></p>")[0]','f("<p></p>")','f("<p></p>").text','bool(f("<p></p>"))',
        'f("<p></p>")[0].get("x")','f("<p></p>")[0].tag=2',
        'len(f("<p></p>"),1)','f(open("MUST_NOT_EXIST","w"))[0].tag',
        'f("<p></p>"+"")[0].text','f("<p>\\ud800</p>")[0].text','f("<p>\\x00</p>")[0].tag',
        'f("<p>\\ufffe</p>")[0].tag','f("<p>&amp;</p>")[0].text',
        'f("<p>&#x41;</p>")[0].text','f("<!DOCTYPE html><p></p>")[0].tag',
        'f("<!--x--><p></p>")[0].tag','f("<?xml?><p></p>")[0].tag',
        'f("<p><![CDATA[x]]></p>")[0].tag',
        'f('+repr('<b>'+'x'*65530+'</b>')+')[0].tag',
        'H.parse("x")','H.HTMLParser()','from html5lib import *','from html5lib import HTMLParser',
        'import html5lib as print','from html5lib import parseFragment as __builtins__','H=2','f=2',
        'x="<p></p>"\nf(x)[0].tag','n=0\nf("<p></p>")[n].tag',
        'def len(x: int) -> int:\n    return x\nlen(f("<p></p>"))',
    ]

def runtime_docs():
    yield from ('<p>','<p></div>','<p><b></b></p>','<b><i>x</i></b>','<p/>','<p a="x"></p>',
                '<p x></p>','<p></p a>','<p></p/>','<p>text','<b>literal < text</b>','<b></b><',
                '<b></b></b>','<svg></svg>','<img></img>','<script></script>','<style></style>',
                '<table></table>','<html></html>','<x:p></x:p>','<p\u00a0></p>','<p-1></p-1>',
                '<p0></p0>','<b></b>'*4097)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--six',type=Path,required=True)
    ap.add_argument('--webencodings',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheels={'html5lib':args.reference.resolve(),'six':args.six.resolve(),'webencodings':args.webencodings.resolve()}
    for name,p in wheels.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[name]
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
    with tempfile.TemporaryDirectory(prefix='aor-html5lib-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":os.pathsep.join(map(str,wheels.values()))}
        def run(argv,e=env):
            return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
        def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
        probe=run([sys.executable,'-S','-c',"import html5lib,six,webencodings,importlib.metadata,sys; print(html5lib.__version__,six.__version__,importlib.metadata.version('webencodings')); assert sys.argv[1] in html5lib.__file__ and sys.argv[2] in six.__file__ and sys.argv[3] in webencodings.__file__",*wheels.values()],refenv)
        require(probe);assert probe.stdout==b'1.1 1.17.0 0.6.1\n'
        values=list(docs())
        for start in range(0,len(values),24):
            snippets=[]
            for j,(d,n) in enumerate(values[start:start+24]):
                call=['html5lib.parseFragment','H.parseFragment','f'][j%3]
                suffix='' if j%2==0 else ',namespaceHTMLElements=False'
                expression=f'{call}({d!r}{suffix})'
                snippets.append(f'print(len({expression}))')
                if n:
                    index=0 if j%3==0 else -1
                    snippets.extend([f'print({expression}[{index}].tag)',f'print({expression}[{index}].text)',f'print({expression}[{index}].text is None)'])
            src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_html5lib' in rust.read_bytes()
            src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout
                sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
            count+=len(values[start:start+24])
        # Do not execute arbitrary/malformed HTML through other libraries.
        badcases=[(f'print(len(f({value!r})))',b'html5lib subset HTML error') for value in runtime_docs()]
        badcases += [(f'print(f({doc!r})[{idx}].tag)',b'IndexError: child index out of range')
                     for doc,idx in [('',0),('raw',-1),('<p></p>',1),('<p></p>',-2),('<b></b>'*4096,4096)]]
        for statement,token in badcases:
            src.write_text(HEADER+statement+'\n')
            require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                r=run([exe],env|{'PATH':''})
                assert r.returncode==1 and not r.stdout and token in r.stderr,(statement[:100],r.returncode,r.stderr)
                bad+=1
        for line in atomic_statements():
            src.write_text(HEADER+line+'\n')
            for mode in ('stdout','new','existing'):
                rust.unlink(missing_ok=True)
                if mode=='existing':rust.write_bytes(b'old')
                r=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])])
                assert r.returncode!=0 and not r.stdout and b'input.py:' in r.stderr,(line[:100],r.returncode,r.stderr)
                assert rust.read_bytes()==b'old' if mode=='existing' else not rust.exists()
                assert not (folder/'MUST_NOT_EXIST').exists()
                atomics+=1
        src.write_text('print(1)\n');plain=run([sys.executable,converter,src]);require(plain)
        for decl in ('import html5lib\n','import html5lib as H\n','from html5lib import parseFragment\n','from html5lib import parseFragment as f\n'):
            src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got)
            assert got.stdout==plain.stdout and b'mod py_html5lib' not in got.stdout
    print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural/index failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
