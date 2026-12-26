"""Pinned JMESPath 1.1.0 bounded literal field/index paths vs compiled Rust."""
from __future__ import annotations
import argparse,hashlib,importlib.metadata,json,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
PIN='a5663118de4908c91729bea0acadca56526eb2698e83de10cd116ae0f4e97c64'
ROOT=Path(__file__).resolve().parents[1]
HEADER='import jmespath as j\nfrom jmespath import search as s\n'
MIN,MAX=-(1<<127),(1<<127)-1
ALPHABET=''.join(chr(c) for c in range(256))+'Яёé😃\U0010ffff\u2028\u2029\ufeff'

def docs():
    yield from (
        ('a[0].b',{'a':[{'b':'🦀'}, {'b':2}]}),
        ('a[-1].b',{'a':[{'b':'a'}, {'b':MAX}]}),
        ('[0][1].a',[['x',{'a':True}]]),
        ('a[4].b',{'a':[]}),
        ('a.b',{'a':[1]}),
        ('a[0]',{'a':'abc'}),
        ('a[-0]',{'a':[None]}),
        ('a',{'a':MIN}),
        ('a',{'a':ALPHABET}),
        ('a',{'a':'é'*2047}),
        ('a',{'a':False}),
        ('a',{'a':None}),
        ('a',{'é'*128:1,'\x00':2}),
        ('x'*256,{'x'*256:1}),
        ('a'+'.a'*15,{}),
        ('a[0]',None),
        ('[0]',1),
        ('[0]',True),
        ('[0]',"test"),
        ('[0]',{'0':'a'}),
        ('[0]',[]),
        ('[-2147483648]',[1]),
        ('[2147483647]',[1]),
        ('[-64]',list(range(64))),
        ('[-65]',list(range(64))),
        ('[63]',list(range(64))),
        ('[64]',list(range(64))),
        ('k63',{f'k{i}':i for i in range(64)}),
        ('[0][0]',[list(range(n)) for n in (63,63,63,62)]),
        ('a',{'a':'x'*4095}),
        ('[0]'*8,[[[[[[[[1]]]]]]]]),
        ('_0',{'_0':True}),
        ('null',{'null':'not a literal'}),
        ('true',{'true':42}),
        ('false',{'false':"word"}),
        ('x[0][0][0].a',{'x':[[[{'a':False}]]]}),
    )
    rng=random.Random(1662026)
    names=['a','b','_c','abc0','Field_2','missing','A','null','false','true','x2']
    scalars=[None,True,False,0,MIN,MAX,-154,'',ALPHABET,'e\u0301','ё','\x00']
    for i in range(650):
        # Build a small tree around the initial intended hit path; mutate
        # selectors to miss/wrong-container/out-of-range, including -0.
        desired=rng.choice(scalars+[rng.randint(MIN,MAX)])
        parts=[]
        for k in range(rng.randrange(1,8)):
            if rng.randrange(2):
                key=rng.choice(names)
                inner={key:desired}
                if key!='other': inner['other']=rng.choice(scalars)
                desired=inner;parts.append(key)
            else:
                idx=rng.randrange(4);total=idx+1+rng.randrange(3)
                ar=[rng.choice(scalars) for _ in range(total)]
                ar[idx]=desired
                if rng.randrange(2): idx-=total
                desired=ar;parts.append(f'[{idx}]')
        parts.reverse()
        if i%4==0:
            at=rng.randrange(len(parts));parts[at]='[100]' if parts[at].startswith('[') else 'not_found'
        if i%7==0:
            parts+=['missing']
        path=''
        for p in parts:
            path+=('' if not path or p.startswith('[') else '.')+p
        # Check size so accepted generated documents respect admitted payload cap.
        def size(v):
            if type(v) is str:return len(v.encode())
            if type(v) is list:return sum(size(x) for x in v)
            if type(v) is dict:return sum(len(k.encode())+size(x) for k,x in v.items())
            return 0
        if size(desired)<=4096:yield path,desired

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
    all_docs=list(docs());total=runs=rejects=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-jmespath-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import jmespath,importlib.metadata,sys; print(importlib.metadata.version('jmespath')); assert sys.argv[1] in jmespath.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'1.1.0\n'
        src.write_text("import jmespath,json\ndocs="+repr(all_docs)+"\nprint(json.dumps([i for i,(p,v) in enumerate(docs) if type(jmespath.search(p,v)) not in (dict,list)]))\n",encoding='utf-8')
        oracle=run([sys.executable,'-S',src],folder,refenv);require(oracle)
        admitted=[all_docs[i] for i in json.loads(oracle.stdout)]
        for i in range(0,len(admitted),32):
            statements=[f"print({'s' if (i+j)%2 else 'j.search'}({p!r},{v!r}))"
                        for j,(p,v) in enumerate(admitted[i:i+32])]
            src.write_text(HEADER+'\n'.join(statements)+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_jmespath' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        operations=[
            's()','s("a")','s("a",{},1)','s(expression="a",data={})','s("a",{},options=None)',
            's(*["a",{}])','s("",{})','s(1,{})','s("é",{})',
            'p="a"\ns(p,{})','s("a", x)','x=1\ns("a",x)',
            's("a",{"a":[1]})','s("a",{"a":{"b":1}})','s("[0]",[[]])',
            's("a",{"a":1.0})','s("a",{"a":1j})','s("a",{"a":b"a"})',
            's("a",{"a":1+2})','s("a",{"a":True,"a":False})','s("a",{**{}})',
            's("a",{1:2})','s("a", (1,2))','s("a",{1,2})','s("a",*[{}])',
            's("a",[*[1]])','s("a",{"a":"\\ud800"})','s("a",{"\\udfff":0})',
            's("a",{"a":'+str(MAX+1)+'})','s("a",{"a":'+str(MIN-1)+'})',
            's("a",'+repr({'x':'a'*4096})+')',
            's("a",'+repr({'é'*129:1})+')',
            's("a",'+repr(list(range(65)))+')',
            's("a",'+repr({str(i):i for i in range(65)})+')',
            's("a",'+repr([list(range(n)) for n in (63,63,63,63)])+')',
            's("a",'+repr([[[[[[[[[1]]]]]]]]])+')',
            's("a",open("MUST_NOT_EXIST","w"))','j.compile("a")',
            'from jmespath import *','from jmespath import Options','import jmespath as print',
            'from jmespath import search as __builtins__','s=2','j=2',
        ]
        for path in ('a[+1]','a[01]','a[-01]','a[00]','a[]','a[1:2]','a[*]','*.a','a[?b]',
                     'length(a)','a || b','a | b','a[0]b','a.[0]','a..b','a.', '.a','a[1.0]',
                     'a[2147483648]','a[-2147483649]','a["b"]','"a"','a."b"','a b','a[ 0 ]',
                     'a'+'.a'*16,'a'*257,'[0]*','[0].','a[-]','a[1'):
            operations.append(f's({path!r},{{}})')
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt,arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in ('import jmespath\n','import jmespath as J\n','from jmespath import search\n','from jmespath import search as S\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_jmespath' not in b.stdout
    print(f'PASS jmespath: {len(admitted)} reference paths, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
