"""Pinned Pygments2.21.0 bounded literal assignment lexer vs native projection."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN="2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import pygments\nimport pygments as pg\nfrom pygments import lex as L\nfrom pygments.lexers import PythonLexer as P\n"
RESERVED="abs,aiter,all,and,any,as,assert,async,await,bin,bool,break,breakpoint,bytearray,bytes,callable,chr,class,classmethod,cls,compile,complex,continue,def,del,delattr,dict,dir,divmod,elif,else,enumerate,eval,except,filter,finally,float,for,format,from,frozendict,frozenset,getattr,global,globals,hasattr,hash,hex,id,if,import,in,input,int,is,isinstance,issubclass,iter,lambda,len,list,locals,map,max,memoryview,min,next,nonlocal,not,object,oct,open,or,ord,pass,pow,print,property,raise,range,repr,return,reversed,round,self,sentinel,set,setattr,slice,sorted,staticmethod,str,sum,super,try,tuple,type,vars,while,with,yield,zip".split(',')
def docs():
    yield from ["x=1","x = 0","x=-0","y=+0","value=999","  x\t=\t -42\t ","match = 99","case = -99","lazy=0",
                "x=1\r","x=1\r\n","x=1\n","x=1\r\ny=2\rz=3\n","\tvalue = 1\r\n","name_"+"x"*59+" = "+"1"*64,
                "x=1\n"*15+"z=2","x=1\r\n"*15+"z=2\r","\t"*4093+"x=1"]
    rng=random.Random(1832026)
    for i in range(240):
        lines=[]
        for _ in range(rng.randrange(1,5)):
            name=rng.choice(["x","val","answer","data_123","v_"+"a"*62,"z9","match","case","list_x","ifx","lazy","sample"])
            num=rng.choice(["0","1","42","999","8"*64,str(rng.randrange(1,10**18))])
            ws=lambda:rng.choice([""," ","\t"," \t ","  ","\t "])
            lines.append(ws()+name+ws()+"="+ws()+rng.choice(["","+","-"])+num+ws())
        source=''.join(v+(rng.choice(["\n","\r","\r\n"]) if j+1<len(lines) else "") for j,v in enumerate(lines))
        if rng.randrange(2):source+=rng.choice(["\n","\r","\r\n"])
        yield source
def index_count(s):
    import re
    lines=s.replace("\r\n","\n").replace("\r","\n").removesuffix("\n").split("\n")
    n=0
    for line in lines:
        m=re.fullmatch(r"([ \t]*)([a-z][a-z0-9_]{0,63})([ \t]*)=([ \t]*)([+-]?)(0|[1-9][0-9]{0,63})([ \t]*)",line)
        assert m and m[2] not in RESERVED,s
        n+=4+sum(bool(m[i])for i in (1,3,4,5,7))
    return n
def fixture(rows,offset=0):
    names=["pygments.lex","pg.lex","L"]
    out=[HEADER]
    for i,s in enumerate(rows):
        f=names[(i+offset)%3]
        expr=f"list({f}({s!r},P()))";n=index_count(s)
        out.append(f"print(len({expr}))")
        indices=list(range(n)) if n<=32 and len(s)<512 else [0,1,n//2,n-2,n-1]
        for j in indices:
            idx=j if (i+j)%2==0 else j-n
            out.append(f"print(str({expr}[{idx}][0]),{expr}[{idx}][1],sep='|',end=';')")
        out.append("print()")
    return '\n'.join(out)+'\n'
def rejects():
    bad=["","\n","\r","x=1\n\n","\nx=1","x=1\n\ny=2","x =","x= 1 2","x= + 1","x = 012","x=00","x=1_2","x=0xff","x=.3","x=1.2","x=1j",
         "x==1","x:=1","X=1","_x=1","aBc=1","x=1 #comment","x=print(1)","x=1; y=2","x=1\0","x=1\v","x=1\f",
         "é=1","x=١","x=1\u00a0","x=1\u2028","x=1\ud800","\ufeffx=1","x"*65+"=1","x="+"9"*65,
         "x=1\n"*17," "*4094+"x=1"]
    bad += [name+"=1" for name in RESERVED]
    out=[f"len(list(L({s!r},P())))" for s in bad]
    out += ["L('x=1',P())","P()","list(L('x=1',P()))","list(L('x=1',P()))[0]","list(L('x=1',P()))[0][0]",
            "str(list(L('x=1',P()))[0])","str(list(L('x=1',P()))[0][2])","list(L('x=1',P()))[0][-1]",
            "list(L('x=1',P()))[True][1]","list(L('x=1',P()))[4][1]","list(L('x=1',P()))[-5][1]","list(L('x=1',P()))[0:2][1]",
            "i=0\nlist(L('x=1',P()))[i][1]","s='x=1'\nlen(list(L(s,P())))","len(list(L('x=1',P(stripnl=False))))",
            "len(list(L('x=1',P(),x=True)))","len(list(L('x=1',P,)))","len(list(L('x=1',pg.PythonLexer())))",
            "len(list(L('x=1',P(),None)))","len(list(L(code='x=1',lexer=P())))","len(list(L('x=1',P()),[]))",
            "len(list(L(open('MUST_NOT_EXIST','w'),P())))","len(list(L(b'x=1',P())))",
            "from pygments import PythonLexer","from pygments.lexers import Python3Lexer","from pygments.lexers import *",
            "import pygments.lexers","import pygments as list","from pygments.lexers import PythonLexer as __builtins__",
            "P=1","L=2","pg=1","pygments=1","from pygments import highlight",
            "def f(list:int)->int:\n    return len(list(L('x=1',P())))\nprint(f(2))",
            "def f(len:int)->int:\n    return len(list(L('x=1',P())))\nprint(f(2))",
            "def f(str:int)->str:\n    return str(list(L('x=1',P()))[0][0])\nprint(f(2))",
            "list=1\nprint(len(list(L('x=1',P()))))",
            "__builtins__=1\nprint(len(list(L('x=1',P()))))",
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
    with tempfile.TemporaryDirectory(prefix='aor-pygments-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import pygments,sys; print(pygments.__version__); assert sys.argv[1] in pygments.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'2.21.0\n'
        for i in range(0,len(all_docs),12):
            src.write_text(fixture(all_docs[i:i+12],i),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_pygments' in rust.read_bytes()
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
            src.write_text(header+'\nprint(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_pygments' not in b.stdout
    print(f'PASS pygments: {len(all_docs)} reference docs, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {atomic} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
