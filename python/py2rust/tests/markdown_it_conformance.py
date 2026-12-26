"""Pinned markdown-it-py 4.4.0 CommonMark restricted headings/list parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
    'markdown-it-py':'54aabf22be5c222fb6267aa11bed4c616658c7cee1ba0dc9bd87a1e3258395ad',
    'mdurl':'84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8',
}
ROOT=Path(__file__).resolve().parents[1]
HEADER='import markdown_it\nimport markdown_it as M\nfrom markdown_it import MarkdownIt as md\n'

def docs():
    yield from ('# Title!', '###### Last', '## Привет & мир > "x"\n- One\n- Two',
                '- one\n\n- two','- one\n\n\n- two','- one\n\n+ two',
                '2. two\n4. four','0) zero\n1) one','- one\n# Head\n- two',
                '- 1234567890. text','## A\r\n\r- Test\r\n\r\n- Word',
                '* one\n\n2) next','2. one\n1. two\n\n- three',
                '999999999. Max\n0. Second','   \n# Head\n  \n',
                '# A "B" and \'C\' & D > E','- 🦀\u00ad\u034f\U0010ffff',
                '# A\uFEFF\uFFFD\U00010000','# 1. heading','- 1',
                '# A-B+C=Result? Yes!','- A& B'.replace('&',' &'),
                '# '+'x'*4096,'# '+'ё'*2048,
                ('# A\n'*512),('# A\r\n'*512),
                ('# '+'x'*4096+'\n')*15+'# '+'x'*4049)
    rng=random.Random(1782026)
    bodies=['One','Two','A-2','Привет мир','中','🦀 café','A & B','A > B',
            'First "quote" and \'apostrophe\'','M+N=Q','Item!','123','10.00',
            '9999999999. Text','Ж\u0301','A\uFEFF\uFFFD','Foo: bar; baz, yes.',
            'X (one)','a--b','A  B','A &  B','A "']
    styles=['-','+','*','. ',') ']
    for i in range(650):
        lines=[]
        prior_style=None
        if rng.randrange(3)==0:lines+=['','  ']
        for j in range(rng.randrange(1,8)):
            if rng.randrange(3)==0:
                lines+=['#'*rng.randrange(1,7)+' '+rng.choice(bodies)]
                prior_style=None
            else:
                style=rng.choice(styles)
                if prior_style is not None and prior_style!=style:lines+=['']
                n=rng.randrange(1,7)
                for k in range(n):
                    if k and rng.randrange(4)==0:lines+=[' ']
                    marker=style if len(style)==1 else str(rng.randrange(0,1000000000))+style[0]
                    lines+=[marker+' '+rng.choice(bodies)]
                prior_style=style
            if rng.randrange(3)==0:lines+=['','   ']
        if rng.randrange(2):lines+=['']
        sep=rng.choice(['\n','\r','\r\n'])
        yield sep.join(lines)

def atomic_statements():
    return [
        'md().render("# A")','md("default").render("# A")','md("commonmark",{}).render("# A")',
        'md("commonmark",options_update={}).render("# A")','md(preset="commonmark").render("# A")',
        'md(*["commonmark"]).render("# A")','md(1).render("# A")','md("commonmark")',
        'md("commonmark").parse("# A")','md("commonmark").renderInline("# A")',
        'md("commonmark").render()','md("commonmark").render("# A",{})',
        'md("commonmark").render("# A",env={})','md("commonmark").render(src="# A")',
        'md("commonmark").render(*["# A"])','md("commonmark").render(b"# A")',
        'md("commonmark").render(None)','md("commonmark").render("")',
        'md("commonmark").render("# A"+"")','md("commonmark").render(open("MUST_NOT_EXIST","w"))',
        'md("commonmark").render("# A\\tB")','md("commonmark").render("# A\\x00")',
        'md("commonmark").render("# A\\ud800")','md("commonmark").render("# A\\ufffe")',
        'md("commonmark").render("# A\\u0085")','md("commonmark").render("# A\\u00a0B")',
        'md("commonmark").render("# A <b>x</b>")','md("commonmark").render("# A / B")',
        'md("commonmark").render("# A www.example.com")','md("commonmark").render("# A@example.com")',
        'md("commonmark").render("# A [B]")','md("commonmark").render("# A `code`")',
        'md("commonmark").render("# A _B_")','md("commonmark").render("# A\\\\B")',
        'md("commonmark").render('+repr('# '+'x'*65535)+')',
        'from markdown_it import *','from markdown_it import Token','M.MarkdownIt("commonmark").use(1)',
        'import markdown_it as print','from markdown_it import MarkdownIt as __builtins__','M=2','md=2',
        'x="# A"\nmd("commonmark").render(x)','x="commonmark"\nmd(x).render("# A")',
    ]

def runtime_docs():
    yield from (' ','\n','plain paragraph','> quote','---','===','##NoSpace','#','# ','#  A','# A ','# A #',
                '####### Too many',' # indented','-  A','- A ','-','- ','* * *','+ + +','- 1. text',
                '- 1.','- 0) text','- 000000000. text','- - Nested','- N\n  - Nested',
                '- A\n+ B','1. A\n2) B','- A\n1. B','01. A','1000000000. A','1.. A',
                '1.A','1.','1. A\nplaintext','# A *bold*','# A &amp;','# A &B','# !A',
                '# A  > B &C','- A~B','# A|B','# A% B','# '+'x'*4097,'# A\n'*513)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--mdurl',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheels={'markdown-it-py':args.reference.resolve(),'mdurl':args.mdurl.resolve()}
    for name,p in wheels.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[name]
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
    with tempfile.TemporaryDirectory(prefix='aor-markdown-it-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":os.pathsep.join(map(str,wheels.values()))}
        def run(argv,e=env):
            return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
        def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
        probe=run([sys.executable,'-S','-c',"import markdown_it,mdurl,importlib.metadata,sys; print(importlib.metadata.version('markdown-it-py'),importlib.metadata.version('mdurl')); assert sys.argv[1] in markdown_it.__file__ and sys.argv[2] in mdurl.__file__",*wheels.values()],refenv)
        require(probe);assert probe.stdout==b'4.4.0 0.1.2\n'
        values=list(docs())
        for start in range(0,len(values),24):
            snippets=[]
            for j,d in enumerate(values[start:start+24]):
                call=['markdown_it.MarkdownIt','M.MarkdownIt','md'][j%3]
                snippets.append(f'print({call}("commonmark").render({d!r}),end="")')
            src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_markdown_it' in rust.read_bytes()
            src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                got=run([exe],env|{'PATH':''});require(got)
                assert not got.stderr and got.stdout==want.stdout,(start,opt,len(got.stdout),len(want.stdout))
                sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
            count+=len(values[start:start+24])
        # Do not pass unsupported syntax to the reference.
        badcases=[f'print(md("commonmark").render({value!r}),end="")' for value in runtime_docs()]
        for statement in badcases:
            src.write_text(HEADER+statement+'\n')
            require(run([sys.executable,converter,src,'-o',rust]));src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                r=run([exe],env|{'PATH':''})
                assert r.returncode==1 and not r.stdout and b'markdown-it-py subset Markdown error' in r.stderr,(statement[:100],r.returncode,r.stderr)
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
        for decl in ('import markdown_it\n','import markdown_it as M\n','from markdown_it import MarkdownIt\n','from markdown_it import MarkdownIt as md\n'):
            src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got)
            assert got.stdout==plain.stdout and b'mod py_markdown_it' not in got.stdout
    print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
