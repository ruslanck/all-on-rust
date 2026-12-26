"""Pinned jsonpointer 3.12 differential checks for the bounded RFC6901 subset."""
import argparse
import hashlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
PIN="89f391335ee2719ae72149e1bf30a4d4c7c5d92f15a3f53faa8d20cc7c6c7f19"
MIN,MAX=-(1<<127),(1<<127)-1
HEADER="import jsonpointer as j\nfrom jsonpointer import resolve_pointer as r\n"
SCALARS=[None,True,False,MIN,MAX,-1,0,1,1.0,-0.0,1.25,-2.5,"","\x00\n\tё😀","Я\u2028\u2029","a/b","a~b","~01"]
KEYS=["a","b","~","/","~1","~0","~01","a/b","a~b","a~1b","%20","c d","00","0","01","-","-1","١","１","é","😀","\x00","\n","'","\"","\\","a b","", "\u0378","\u2028","\ud7ff","\ue000","\U0010ffff"]
def token(key):
    return str(key).replace("~","~0").replace("/","~1")
def expr(doc,path,mode=None,key=None):
    main=f"r({doc!r},{path!r})"
    if mode=='len': return f"len({main})"
    if mode=='bool': return f"bool({main})"
    if mode=='key': return f"{main}[{key!r}]"
    return main
def collect(doc,current,path,out):
    if type(current) is list:
        out.append((doc,path,'len',None))
        out.append((doc,path,'bool',None))
        for i,v in enumerate(current):
            if type(v) not in (dict,list):
                out.append((doc,path,'key',i-len(current)))
            collect(doc,v,path+'/'+token(i),out)
    elif type(current) is dict:
        out.append((doc,path,'len',None))
        out.append((doc,path,'bool',None))
        for k,v in current.items():
            if type(v) not in (dict,list):
                out.append((doc,path,'key',k))
            collect(doc,v,path+'/'+token(k),out)
    else:
        out.append((doc,path,None,None))
def cases():
    valid=[]
    for doc in SCALARS+[{},[],{'a/b':{'~':[False,'Привет😀',{'':MIN}]}},{'~1':True,'/':None,'~0':MAX,'-':'minus','%20':'literal'},{k:i for i,k in enumerate(KEYS)},list(range(64))]:
        collect(doc,doc,'',valid)
    # Exact allowed depth/size bounds. Key/string payload equals cap.
    depth="leaf"
    for _ in range(8): depth={'a':depth}
    collect(depth,depth,'',valid)
    collect({'a':'x'*4095},{'a':'x'*4095},'',valid)
    rng=random.Random(434987)
    def tree(depth):
        if depth>=3 or rng.randrange(3)==0: return rng.choice(SCALARS)
        if rng.randrange(2): return [tree(depth+1) for _ in range(rng.randrange(0,5))]
        return {k:tree(depth+1) for k in rng.sample(KEYS,rng.randrange(0,5))}
    for _ in range(64):
        doc=tree(0)
        collect(doc,doc,'',valid)
    invalid=[({},'non-slash'),({},'foo~x'),({},'/~'),({},'/~2'),({},'/~\n'),({},'/~/a'),({},'/~😀'),({},'/~0~2'),
             ([], '/01'),([], '/00'),([], '/-1'),([], '/+1'),([], '/١'),([], '/１'),([], '/'),([], '/1\n'),([], '/1.0'),([], '/ 1'),([], '/9'*64),([], '/'+('9'*4095)),([1], '/1'),
             ('abc','/0'),(True,'/a'),(1.0,'/a'),(None,'/x'),(0,'/0'),({'a':[]},'/a/0'),({'b':[True,None,'a\x00😀']},'/x'),
             ({'a':{'b':[True,None,'a\x00😀']}},'/a/missing'), ({'~1':False},'/~1'), ({'%20':True},'/ '),({'a/b':1},'/a/b'),
             ({'a':{'x':2,'y':None}},'/a/z'), ({'':True},'//'),({'a':1},'/a/~2')]
    for _ in range(20):
        keys=rng.sample(KEYS,rng.randrange(0,8))
        doc={'a': {k:rng.choice(SCALARS) for k in keys}}
        invalid.append((doc,'/a/not-present'+str(rng.randrange(100000))))
    return valid,invalid

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN,"wrong reference wheel"
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r): assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    valid,invalid=cases();total=runs=rejects=errors=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-jsonpointer-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import jsonpointer,sys; print(jsonpointer.__version__); assert sys.argv[1] in jsonpointer.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'3.12\n'
        for i in range(0,len(valid),24):
            src.write_text(HEADER+'\n'.join(f"print({expr(*case)})" for case in valid[i:i+24])+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_jsonpointer' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for doc,path in invalid:
            source=expr(doc,path)
            refscript=HEADER+f"try:\n    {source}\nexcept j.JsonPointerException as e:\n    print(str(e))\nelse:\n    raise AssertionError('reference unexpectedly accepted')\n"
            src.write_text(refscript,encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            src.write_text(HEADER+'print("before")\n'+f"print({source})\n"+'print("after")\n',encoding='utf-8')
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode==1 and got.stdout==b'before\n' and got.stderr.endswith(b'runtime error: JsonPointerException: '+want.stdout),(doc,path,got.stdout,got.stderr,want.stdout)
                errors+=1
                sha.update(want.stdout)
        deep=0
        for _ in range(9):deep=[deep]
        operations=[
            'r({})','r({}, "/", None)','r({}, "/", default=None)','r(doc={},pointer="/")','r({},1)','r({},b"/")','r({},*["/"])','r({},**{})',
            'r([], "/-")','r({"a":[]}, "/a/-/0")','r({},"")','r([],"")','r({"a":{}}, "/a")','r({"a":1}, "/missing")["a"]','len(r({}, "/missing"))','bool(r({}, "/missing"))',
            'r({"a":{}}, "")["a"]','r([[1]], "")[0]','r({"a":1}, "")["b"]','r([1], "")[1]','r([1], "")[-2]','r([1], "")[True]','r([1], "")[:]',
            'k="a"\nr({"a":1}, "")[k]','k=0\nr([1], "")[k]','p="/"\nr({"":1},p)','d={}\nr(d,"/a")','x=1\nr({"a":x},"/a")','r({"a":1,"a":2}, "/a")','r({1:2},"/1")','r({**{}}, "/a")','r([*[]], "/0")','r((1,2),"/0")','r(bytes(),"")','r(1e999,"")','r(170141183460469231731687303715884105728,"")','r(-170141183460469231731687303715884105729,"")','r("\\ud800","")',
            'len=1\nprint(len(r([], "")))','bool=1\nprint(bool(r({}, "")))','__annotations__=False\nx:int=1',
            'from jsonpointer import *','from jsonpointer import set_pointer','from jsonpointer import resolve_pointer as __builtins__','import jsonpointer as print','j.set_pointer({},"/x",1)','j.JsonPointer("/")','r=2','j=2',
            'len(r('+repr(deep)+',""))',
            'len(r('+repr([0]*65)+',""))',
            'len(r('+repr({str(i):0 for i in range(65)})+',""))',
            'len(r('+repr([[0]*63]*4)+',""))',
            'r('+repr({"x"*257:1})+',"/x")',
            'r('+repr({"a":"x"*4096})+',"/a")',
            'r({},'+repr("/"*65)+')',
            'r({},'+repr("/"+"x"*4096)+')',
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt,arg,rejected.stdout,rejected.stderr)
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in ('import jsonpointer\n','import jsonpointer as J\n','from jsonpointer import resolve_pointer\n','from jsonpointer import resolve_pointer as R\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_jsonpointer' not in b.stdout
    print(f'PASS jsonpointer: {len(valid)} valid literal projections, {runs} actual successful binaries, {total} exact stdout bytes, {len(invalid)} invalid cases/{errors} actual failing binaries with exact reference messages, combined SHA {sha.hexdigest()}, {len(operations)*2} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
