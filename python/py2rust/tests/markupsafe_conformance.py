"""Pinned MarkupSafe3.0.4 native escape/immutable Markup subset."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN="8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import markupsafe\nimport markupsafe as ms\nfrom markupsafe import escape as E\n"
BASE=["","<>&'\"","&amp; &lt; &#39; &#34;","","abc\0\n\r\t","Русский мир 🦀","é e\u0301","\uffff\U0010ffff","\ufeff\u200d","\u2028\u2029"]
def docs():
    yield from BASE
    yield ''.join(map(chr,range(256)))
    yield "x"*4096
    yield "&"*4096
    yield '"' *4096
    yield "é"*2048
    yield "🦀"*1024
    rng=random.Random(1802026)
    for i in range(600):
        text=[]
        for j in range(rng.randrange(0,60)):
            if rng.randrange(3)==0:
                c=rng.randrange(0x110000)
                if 0xd800<=c<=0xdfff:c=0xe000
                text.append(chr(c))
            else:text.append(rng.choice("abc <>#&'\"\0\u2028\n\t\r"))
        yield ''.join(text)
def fixture(rows,offset=0):
    names=["markupsafe.escape","ms.escape","E"]
    # Every escape is assigned as a distinct inferred Markup and then projected.
    # Only ordinary-string re-escape is subject to the 4096-byte source cap.
    out=[HEADER,"def once(value: str) -> str:\n    print('once')\n    return value\n"]
    for i,v in enumerate(rows):
        f=names[(i+offset)%3]
        out += [f"a={f}(once({v!r}))", "b=a", f"a={f}('')",
                "print(b, len(b), bool(b), not a)",f"print({f}(b),len({f}(b)),str(b))",
                "print(f'{b}',b or a,a or b,a and b,b and a)"]
        # Worst-case escaping output bound. Reference itself decides actual text.
        if len(v.encode("utf-8"))<=819:
            out += [f"print({f}(str(b)))"]
    return '\n'.join(out)+'\n'
def rejects():
    out=[
        "E()", "E(1)", "E(True)", "E(1.0)", "E(None)", "E(b'x')", "E([1])", "E('x', 'y')",
        "E(s='x')","E('x',foo=True)","E(*['x'])","E(**{})","E('a',**{})",
        "ms.Markup('<b>')","from markupsafe import Markup","from markupsafe import escape_silent",
        "from markupsafe import soft_str","from markupsafe import *","ms.escape_silent('<b>')",
        "ms.escape.__name__", "ms._speedups", "E(open('MUST_NOT_EXIST','w'))",
        "a=E('x')\na.unescape()", "a=E('x')\na.striptags()", "a=E('x')\na.__html__()",
        "a=E('x')\na.upper()", "a=E('x')\na[0]", "a=E('x')\na[:1]",
        "a=E('x')\na+'x'", "a=E('x')\n'x'+a", "a=E('x')\na+E('x')",
        "a=E('x')\na==E('x')","a=E('x')\na!='x'","a=E('x')\na is E('x')",
        "a=E('x')\na is a","a=E('x')\n'x' in a","a=E('x')\nrepr(a)",
        "a=E('x')\ntype(a)", "a=E('x')\nint(a)", "a=E('x')\na='raw'",
        "a=E('x')\na[0]='x'","a=E('x')\na.test='raw'","a=E('x')\nfor v in a:\n    print(v)",
        "a=E('x')\nprint(f'{a!r}')", "a=E('x')\nprint(f'{a:5}')",
        "a=E('x')\nprint('x',sep=a)", "a=E('x')\nprint('x',end=a)",
        "import markupsafe as str","from markupsafe import escape as __builtins__",
        "ms=2","E=2","markupsafe=2","E('\\ud800')","E('\\udfff')",
        "E("+repr("x"*4097)+")","E("+repr("🦀"*1025)+")", "E("+repr("é"*2049)+")",
    ]
    return out
def bounds():
    huge="'"*4096
    yield HEADER+f"s={huge!r}\na=E(s)\nprint(len(a),len(E(a)))\nE(str(a))\n", b"20480 20480\n", 7
    huge="x"*4097
    yield HEADER+f"s={huge!r}\nprint('before')\nE(s)\n",b"before\n",6
    huge="é"*2049
    yield HEADER+f"s={huge!r}\nprint('before')\nE(s)\n",b"before\n",6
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
    all_docs=list(docs());total=runs=atomic=n_errors=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-markupsafe-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference'
        # Extract only the fixed verified reference distribution, not arbitrary archive entries.
        with zipfile.ZipFile(wheel) as z:
            for n in z.namelist():
                p=Path(n)
                if p.parts[0]=='markupsafe' and not n.endswith('/'):
                    assert len(p.parts)==2 and '..' not in p.parts
                    z.extract(n,ref)
        refenv=env|{"PYTHONPATH":str(ref)}
        probe=run([sys.executable,'-S','-c',"import markupsafe,markupsafe._speedups as c,sys; assert sys.argv[1] in markupsafe.__file__ and sys.argv[1] in c.__file__ and 'ExtensionFileLoader' in type(c.__loader__).__name__",ref],folder,refenv);require(probe)
        for i in range(0,len(all_docs),24):
            src.write_text(fixture(all_docs[i:i+24],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_markupsafe' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for source,out,line in bounds():
            src.write_text(source)
            require(run([sys.executable,converter,src,'-o',rust],folder));src.unlink()
            for flags in ([],['-O']):
                require(run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder))
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode==1 and got.stdout==out and b'markupsafe.escape requires str <=4096 UTF-8 bytes' in got.stderr and f":{line}:1:".encode() in got.stderr,(line,got)
                n_errors+=1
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
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_markupsafe' not in b.stdout
    print(f'PASS markupsafe: {len(all_docs)} reference docs, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {n_errors} native bounds errors, {atomic} atomic rejects, 3 inert imports')
if __name__=='__main__':main()
