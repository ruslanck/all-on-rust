"""Pinned Markdown3.11.4 restricted headings/plain paragraphs vs native Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="2e30b19cead1968f391206e184ca67dfe6805c2eb8f383fb07b4dc90f8288075"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import markdown\nimport markdown as m\nfrom markdown import markdown as md\n"
TEXT=["Hello","крест мир","a < b > c & x","&","< b","quote \"x\" 'y'","a >","a! (b)","end.","1.foo","0.","a  b","\u0081\u009f","\ud7ff\ue000\ufffd\ufffe\U0010ffff","éё🦀文","e\u0301","\ufeffa","a\u200db","a\u00adb","a; b","a!? : x"]
def docs():
    yield from [""," ","   ","\r\n\r\n","# Title","## Привет мир","hello","hello\nworld","a\n\nb",
        "# A\n# B","a\n# B","# One\nbody","a & b","a < b > c",'a "b" & >',
        "hello ","hello \nworld","hello\nworld ","hello\r\nworld","#  A  ","# Title ##",
        "# a ######","### & ###","\n# title\n","abc\n \nxyz","abc\n# x\nabc","# a & b","# a < b",
        "   \nA","\n   \nA","1.foo","0.","< b","x\n   \ny","a"*4096,"é"*2048,
        "\n"*63,"\r\n"*63,"a\n"*63+"b","a\r"*63+"b","###### x ######",
        "# "+"a"*4094,"# x\r## y\r\na\n   \nend", "Abc\n\n## X\ntext\n\r\n## Y"]
    for s in TEXT:
        yield s
        yield "# "+s
        yield "# "+s+" ##"
        yield s+("\n" if s=="0." else " \n")+s
    rng=random.Random(1772026)
    for i in range(500):
        rows=[]
        for j in range(rng.randrange(1,14)):
            case=rng.randrange(4)
            if case==0:rows.append(" "*rng.randrange(4))
            elif case==1:
                line="#"*rng.randrange(1,7)+" "*rng.randrange(1,6)+rng.choice(TEXT)
                line+=(" "*rng.randrange(1,4)+"#"*rng.randrange(1,7)) if rng.randrange(3)==0 else " "*rng.randrange(4)
                rows.append(line)
            else:
                value=rng.choice(TEXT)
                rows.append(value+(" " if value!="0." and rng.randrange(3)==0 else ""))
        doc=''.join(v+(rng.choice(["\n","\r","\r\n"]) if j+1<len(rows) else "") for j,v in enumerate(rows))
        if rng.randrange(3)==0:doc+=rng.choice(["\n","\r\n","\r"])
        if len(doc.encode('utf-8'))<=4096:yield doc

def fixture(rows,offset=0):
    names=["markdown.markdown","m.markdown","md"]
    return HEADER+'\n'.join(f"print({names[(i+offset)%3]}({doc!r}))" for i,doc in enumerate(rows))+'\n'
def rejects():
    bad=[
        "    ","    \nA","x\n    \ny","    x"," a","a  ","a  \nb","\tX","a\tb","\0","a\x7f","a\x02",
        "a\u0085b","a\u00a0b","a\u2028b","a\u2029b","a\u2003b","a\ud800",
        "#Title","#","###","#   ","####### Title"," # Title","# x # #","# x#","# x ## ","# x #######",
        "# x <  ##","# x#z","# x [a]","# \tX","# *x*","a # z","**bold**","_em_","\\*","\x60code\x60","~~~",
        "- bullet","+ bullet","* bullet","> quote","= setext","text\n---","text\n===","1. list","0001. list",
        "[link](x)","![img](x)","<b>x</b>","<script>x</script>","&amp;","x&x","x&#1;","a &foo","a <", "<https://foo>",
        "http://example","HTTPS://x","ftp://x","file:path","mailto:x","WWW.example","https:something","foo://x",
        "a"*4097,"é"*2049,"\n"*64,"a\n"*64,
    ]
    out=[f"md({v!r})" for v in bad]
    out += [
        "md()","md(None)","md(1)","md(b'x')","md(True)","md('x',[])","md('x',extensions=[])",
        "md('x',output_format='xhtml')","md(text='x')","md(*['x'])","x='x'\nmd(x)",
        "md(open('MUST_NOT_EXIST','w'))","md(['x'])","m.Markdown()","from markdown import Markdown",
        "from markdown import *","import markdown as str","from markdown import markdown as __builtins__",
        "m=2","md=2","markdown=2","md(f'x')","md('x',**{})","m.markdownFromFile(input='x')",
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
    with tempfile.TemporaryDirectory(prefix='aor-markdown-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import markdown,sys; print(markdown.__version__); assert sys.argv[1] in markdown.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'3.11.4\n'
        for i in range(0,len(all_docs),24):
            src.write_text(fixture(all_docs[i:i+24],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_markdown' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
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
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_markdown' not in b.stdout
    print(f'PASS markdown: {len(all_docs)} reference docs, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, 3 inert imports')
if __name__=='__main__':main()
