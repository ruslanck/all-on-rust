"""Pinned cssselect2 0.10.1 simple selector-list specificity parity."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PINS={
    'cssselect2':'25cc4494d55985d6a6da359be48da6ce98c28dcbafa2314c383ace3fc32ec868',
    'tinycss2':'3415ba0f5839c062696996998176c4a3751d18b7edaaeeb658c9ce21ec150661',
    'webencodings':'7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b',
}
ROOT=Path(__file__).resolve().parents[1]
HEADER='import cssselect2\nimport cssselect2 as C\nfrom cssselect2 import compile_selector_list as f\n'

def docs():
    yield from (('div.note',1),('*',1),('#id',1),('.c',1),('*#id.c.c#id',1),
                ('DiV.foo#Foo',1),('p,p,p',3),('\t\r\n\x0c div.note,\x0c#id \r\n',2),
                ('_'+'a'*127,1),('#_'+'a'*127,1),('p'+'.c'*64,1),
                ('#i'*64,1),(','.join(['*']*64),64),(' '*4095+'*',1),
                ('*'+(' '*(4096-1)),1),('abc-_-123.a1-b_2#__z',1))
    rng=random.Random(1752026)
    names=['a','b','P','_node','node-1','a-b_c9','x123','_','div','a--b','ABC','root_1']
    ws=['',' ','\t','\n','\r\n','\x0c',' \t\r\n']
    for i in range(650):
        count=rng.randrange(1,9)
        selectors=[]
        for _ in range(count):
            base=rng.choice(['','*',*names])
            n=rng.randrange(1 if not base else 0,10)
            suffix=''.join(rng.choice(['#','.'])+rng.choice(names) for _ in range(n))
            selectors.append(base+suffix)
        s=rng.choice(ws)+selectors[0]
        for x in selectors[1:]:
            s+=rng.choice(ws)+','+rng.choice(ws)+x
        yield s+rng.choice(ws),count

def atomic_statements():
    return [
        'f()[0].specificity','f(1)[0].specificity','f(b"div")[0].specificity',
        'f("div",{})[0].specificity','f("div",namespaces={})[0].specificity',
        'f(input="div")[0].specificity','f(*["div"])[0].specificity',
        'f("div")[True].specificity','f("div")[1+1].specificity','f("div")[65].specificity',
        'f("div")[-65].specificity','f("div")[:].specificity','f("div")["0"].specificity',
        'f("div")[0].test(1)','f("div")[0].pseudo_element',
        'f("div")[0]','f("div")','f("div").specificity','bool(f("div"))',
        'len(f("div"),1)','f(open("MUST_NOT_EXIST","w"))[0].specificity',
        'f("div"+"")[0].specificity','f("")[0].specificity','f("é")[0].specificity',
        'f("a\\ud800")[0].specificity','f(r"a\\ b")[0].specificity','f("a/*x*/b")[0].specificity',
        'f('+repr(' '*4096+'*')+')[0].specificity',
        'f("div")[0].specificity[True]','f("div")[0].specificity[1+0]',
        'f("div")[0].specificity[:]', 'f("div")[0].specificity['+str(1<<127)+']',
        'f("div")[0].specificity[0]=1','x,y,z=f("div")[0].specificity',
        'f("div")[0].specificity == f("span")[0].specificity',
        'f("div")[0].specificity < f("span")[0].specificity',
        'f("div")[0].specificity is f("span")[0].specificity',
        '__annotations__=f("div")[0].specificity','__builtins__=f("div")[0].specificity',
        'C.Matcher()','from cssselect2 import *','from cssselect2 import Matcher',
        'import cssselect2 as print','from cssselect2 import compile_selector_list as __builtins__','C=2','f=2',
        'x="div"\nf(x)[0].specificity','n=0\nf("div")[n].specificity',
        'n=0\nf("div")[0].specificity[n]',
        'def len(x:int)->int:\n    return x\nlen(f("div"))',
    ]

def runtime_docs():
    yield from (' ','\t\x0c',',','div,',',div','div,,span','div span','div > span','div+span','div~span',
                'div[attr]','div:hover','div::before','*|div','a|b','|a','#1','.1','#-a','.-a','-a','--a',
                'div#','div.','div..a','div#.a','#a#','div*','*div','**','a #b','div\x00',
                'a'*129,'a'+'.c'*65,','.join(['*']*65),'a\x0bb','a,\x00b','a//b','@font')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--tinycss2',type=Path,required=True)
    ap.add_argument('--webencodings',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc');ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheels={'cssselect2':args.reference.resolve(),'tinycss2':args.tinycss2.resolve(),'webencodings':args.webencodings.resolve()}
    for name,p in wheels.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[name]
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    sha=hashlib.sha256();count=compiles=bad=atomics=outbytes=0
    with tempfile.TemporaryDirectory(prefix='aor-cssselect2-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":os.pathsep.join(map(str,wheels.values()))}
        def run(argv,e=env):
            return subprocess.run([str(x) for x in argv],cwd=folder,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
        def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
        probe=run([sys.executable,'-S','-c',"import cssselect2,tinycss2,webencodings,importlib.metadata,sys; print(importlib.metadata.version('cssselect2'),importlib.metadata.version('tinycss2'),importlib.metadata.version('webencodings')); assert sys.argv[1] in cssselect2.__file__ and sys.argv[2] in tinycss2.__file__ and sys.argv[3] in webencodings.__file__",*wheels.values()],refenv)
        require(probe);assert probe.stdout==b'0.10.1 1.5.1 0.6.1\n'
        values=list(docs())
        for start in range(0,len(values),24):
            snippets=[]
            for j,(d,n) in enumerate(values[start:start+24]):
                call=['cssselect2.compile_selector_list','C.compile_selector_list','f'][j%3]
                expr=f'{call}({d!r})'
                index=-1 if j%2 else 0
                spec=f'{expr}[{index}].specificity'
                snippets.extend([f'print(len({expr}))',f's = {spec}','alias = s',
                                 'print(s, len(s), bool(s), s[0], s[-2], s[2], str(s))',
                                 's = f("*")[0].specificity','print(alias,s)'])
            src.write_text(HEADER+'\n'.join(snippets)+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust]);require(tr);assert b'mod py_cssselect2' in rust.read_bytes()
            src.unlink()
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-C','opt-level='+opt,rust,'-o',exe]))
                got=run([exe],env|{'PATH':''});require(got);assert not got.stderr and got.stdout==want.stdout
                sha.update(got.stdout);outbytes+=len(got.stdout);compiles+=1
            count+=len(values[start:start+24])
        # Do not execute arbitrary/malformed selectors through the reference.
        badcases=[(f'print(len(f({value!r})))',b'cssselect2 subset CSS error') for value in runtime_docs()]
        indexcases=[f'print(f({doc!r})[{idx}].specificity)'
                    for doc,idx in [('a',1),('a',-2),(','.join(['*']*64),64)]]
        indexcases += [f'print(f("a")[0].specificity[{idx}])'
                       for idx in [-4,3,-(1<<63),(1<<63)-1,-(1<<63)-1,1<<63,-(1<<127),(1<<127)-1]]
        for statement in indexcases:
            src.write_text(HEADER+statement+'\n')
            oracle=run([sys.executable,'-S',src],refenv)
            assert oracle.returncode!=0 and not oracle.stdout and b'IndexError:' in oracle.stderr
            badcases.append((statement,oracle.stderr.strip().splitlines()[-1]))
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
        for decl in ('import cssselect2\n','import cssselect2 as C\n','from cssselect2 import compile_selector_list\n','from cssselect2 import compile_selector_list as f\n'):
            src.write_text(decl+'print(1)\n');got=run([sys.executable,converter,src]);require(got)
            assert got.stdout==plain.stdout and b'mod py_cssselect2' not in got.stdout
    print(f'PASS {count} reference documents, {compiles} compiled debug/opt binaries, {outbytes} exact stdout bytes, {bad} native structural/index failures, {atomics} atomic rejects, 4 inert imports; exact stdout SHA {sha.hexdigest()}')
if __name__=='__main__':main()
