"""Bounded jsonpatch1.49 / jsonpointer3.12 operations vs compiled Rust."""
from __future__ import annotations
import argparse, hashlib, os, random, shutil, stat, subprocess, sys, tempfile, zipfile
from pathlib import Path
PINS={
"jsonpatch-1.49-py3-none-any.whl":"2d8558b2e1cb9a5a21b8cfadb295e22d447633673773e9e74b087bd156aa76b1",
"jsonpointer-3.12-py3-none-any.whl":"89f391335ee2719ae72149e1bf30a4d4c7c5d92f15a3f53faa8d20cc7c6c7f19",
}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import jsonpatch as jp\nfrom jsonpatch import apply_patch as p\nimport heapq as h\n"
MIN,MAX=-(1<<127),(1<<127)-1

def array_cases():
    rng=random.Random(13765)
    a=[([],[]),([], [{"op":"add","path":"/-","value":MIN}]),
       ([MIN,MAX],[{"op":"replace","path":"/1","value":MIN}]),
       ([0]*4096,[{"op":"remove","path":"/4095"},{"op":"add","path":"/4095","value":MAX}]),
       ([0]*4095,[{"op":"add","path":"/4095","value":MAX}]),
       ([],[{"op":"add","path":"/-","value":i} for i in range(64)])]
    for _ in range(180):
        initial=[rng.randrange(MIN,MAX+1) for i in range(rng.randrange(0,20))]
        n=len(initial);patch=[]
        for _ in range(rng.randrange(0,30)):
            op=rng.choice(("add","remove","replace")) if n else "add"
            index=rng.randrange(0,n+1 if op=="add" else n)
            path="/-" if op=="add" and index==n and rng.getrandbits(1) else f"/{index}"
            d={"op":op,"path":path}
            if op!="remove":d["value"]=rng.randrange(MIN,MAX+1)
            n+=int(op=="add")-int(op=="remove");patch.append(d)
        a.append((initial,patch))
    return a

def object_cases():
    rng=random.Random(19793)
    def path(key):return "/"+key.replace("~","~0").replace("/","~1")
    known=[{},{"":None,"-":True,"~0":MAX,"/":MIN,"~1":False,"~":None,"🦀":"Я\x00"}]
    cases=[(d,[],d) for d in known]
    cases.append(({"k"*256:"x"*3840},[],{"k"*256:"x"*3840}))
    cases.append(({str(i):i for i in range(64)},[{"op":"remove","path":"/0"},{"op":"add","path":"/~0~1","value":True}],{**{str(i):i for i in range(1,64)},"~/":True}))
    pool=("", "-", "~0","~1","~","/","~/","~01","a/b","Я🦀","x\x00","é","a\n")
    for i in range(200):
        def scalar():
            return rng.choice((None,True,False,rng.randrange(MIN,MAX+1),"Яé🦀\x00\n"))
        doc={k:scalar() for k in rng.sample(pool,rng.randrange(len(pool)+1))}
        result=dict(doc);ops=[]
        for j in range(rng.randrange(0,20)):
            op=rng.choice(("add","remove","replace")) if result else "add"
            k=rng.choice(pool if op=="add" else list(result))
            item={"op":op,"path":path(k)}
            if op=="remove":del result[k]
            else:item["value"]=result[k]=scalar()
            ops.append(item)
        cases.append((doc,ops,result))
    return cases

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference-dir',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    refdir=args.reference_dir.resolve()
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    arrays=array_cases();objects=object_cases();total=runs=rejects=errors=caps=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-jsonpatch-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        for filename,pin in PINS.items():
            wheel=refdir/filename;assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
            with zipfile.ZipFile(wheel) as z:
                for info in z.infolist():
                    name=Path(info.filename)
                    if info.is_dir():continue
                    assert not name.is_absolute() and ".." not in name.parts and not stat.S_ISLNK(info.external_attr>>16)
                    assert info.file_size < 10*1024*1024
                    target=ref/name;target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(z.read(info))
        refenv=env|{"PYTHONPATH":str(ref)}
        version=run([sys.executable,'-S','-c',"import jsonpatch,jsonpointer;print(jsonpatch.__version__,jsonpointer.__version__)"],folder,refenv)
        require(version);assert version.stdout==b'1.49 3.12\n',version.stdout
        def actual(text):
            nonlocal total,runs
            src.write_text(text,encoding='utf-8')
            refresult=run([sys.executable,'-S',src],folder,refenv);require(refresult);assert not refresult.stderr
            conv=run([sys.executable,converter,src,'-o',rust],folder);require(conv)
            data=rust.read_bytes();assert b'mod py_jsonpatch' in data
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-Awarnings','-C','opt-level='+opt,rust,'-o',exe],folder))
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==refresult.stdout and not got.stderr,(got.stdout[:200],refresult.stdout[:200],got.stderr)
                total+=len(got.stdout);runs+=1;sha.update(got.stdout)
        batch=[]
        for i,(doc,ops) in enumerate(arrays):
            batch.extend([f'a={doc!r}', 'b=a',
                          f'x=p(a,{ops!r},in_place=False)','print(a,b,x)',
                          f'y=jp.apply_patch(a,{ops!r},in_place=True)','print(a,b,x,y)'])
            if len(doc)<4095:batch.extend(["h.heappush(y,1)","print(a,b,x,y)"])
            if i%12==11 or i==len(arrays)-1 or len(doc)>1000:
                actual(HEADER+'\n'.join(batch)+'\n');batch=[]
        for i,(doc,ops,result) in enumerate(objects):
            for flag in (False,True):
                expr=f'p({doc!r},{ops!r},in_place={flag})'
                batch.append(f'print(len({expr}),bool({expr}))')
                batch.extend(f'print({expr}[{k!r}])' for k in result)
            if i%8==7 or i==len(objects)-1 or len(doc)>40 or sum(len(k) for k in doc)>255:
                actual(HEADER+'\n'.join(batch)+'\n');batch=[]
        malformed=[
            'p()', 'p([])', 'p([],[],False)', 'p([],[],in_place=1)',
            'p([],[],in_place=False,other=True)', 'p([],[],in_place=False,in_place=True)',
            'p([],[],in_place=not True)','p([], {})','p([],())',
            'p([],"[]")','p([], [{}])','p([], [{"op":"test","path":"/0","value":1}])',
            'p([], [{"op":"add","path":"/0"}])','p([], [{"op":"remove","path":"/0","value":1}])',
            'p([], [{"op":"add","op":"add","path":"/0","value":1}])',
            'p([], [{"op":"add","path":"/0","value":1,"extra":2}])',
            'p([], [{"op":"add","path":"/-","value":True}])',
            'p([], [{"op":"add","path":"/0","value":1.5}])',
            'p([], [{"op":"add","path":"/0","value":[1]}])',
            'p([], [{"op":"add","path":"/0","value":170141183460469231731687303715884105728}])',
            'p([], [{"op":"add","path":"/01","value":1}])',
            'p([], [{"op":"add","path":"/-1","value":1}])',
            'p([], [{"op":"add","path":"","value":1}])',
            'p([], [{"op":"add","path":"/1/2","value":1}])',
            'p([], [{"op":"add","path":"/4097","value":1}])',
            'p([], [{"op":"remove","path":"/-"}])',
            'p([], [{"op":"replace","path":"/-","value":1}])',
            'p([True],[])','p([1,"x"],[])','p(1,[])','p((1,),[])',
            'p('+repr([1]*4097)+',[])',
            'p([],'+repr([{"op":"add","path":"/-","value":1} for _ in range(65)])+')',
            'p({},[])','p({},[])["x"]','p({},[])[1]',
            'len(p({"x":1,"x":2},[]))', 'len(p({1:2},[]))','len(p({"x":[1]},[]))',
            'len(p({"x":1.5},[]))','len(p({"x":b"a"},[]))',
            'len(p({"x":1},[{"op":"remove","path":"/missing"}]))',
            'len(p({"x":1},[{"op":"replace","path":"/missing","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"/bad~2","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"/bad~","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"/nested/key","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"","value":1}]))',
            'len(p('+repr({'a':'x'*4096})+',[]))',
            'len(p('+repr({'k'*257:1})+',[]))',
            'len(p('+repr({str(n):n for n in range(65)})+',[]))',
            'len(p({},[{"op":"add","path":"/x","value":open("NEVER_FILE","w")}]))',
            'jp.JsonPatch([])','jp.make_patch({}, {})',
            'from jsonpatch import *','from jsonpatch import JsonPatch',
            'import jsonpatch as print','from jsonpatch import apply_patch as __annotations__',
            'p=2','jp=2','flag=True\nprint(p([],[],in_place=flag))',
            'patch=[]\nprint(p([],patch))',
            'len=1\nprint(len(p({},[])))','bool=1\nprint(bool(p({},[])))',
        ]
        for statement in malformed:
            src.write_text(HEADER+statement+'\n',encoding='utf-8')
            for mode in ('stdout','new','existing'):
                rust.unlink(missing_ok=True)
                if mode=='existing':rust.write_bytes(b'preserve\n')
                got=run([sys.executable,converter,src,*([] if mode=='stdout' else ['-o',rust])],folder)
                assert got.returncode!=0 and not got.stdout and b'error:' in got.stderr and b'Traceback' not in got.stderr,(statement,got.stdout,got.stderr)
                assert rust.read_bytes()==b'preserve\n' if mode=='existing' else not rust.exists()
                assert not (folder/'NEVER_FILE').exists();rejects+=1
        for n in (0,1,3,10):
            for op in ("add","remove","replace"):
                for flag in (False,True):
                    doc=list(range(n));path=f'/{n+(op=="add")}'
                    patch={"op":op,"path":path}
                    if op!="remove":patch["value"]=0
                    src.write_text(HEADER+f'a={doc!r}\nprint(p(a,[{patch!r}],in_place={flag}))\n')
                    refresult=run([sys.executable,'-S',src],folder,refenv)
                    assert refresult.returncode!=0 and not refresult.stdout
                    expected=refresult.stderr.strip().splitlines()[-1].removeprefix(b'jsonpatch.')
                    require(run([sys.executable,converter,src,'-o',rust],folder))
                    for opt in ('0','3'):
                        require(run([rustc,'--edition=2021','-Awarnings','-C','opt-level='+opt,rust,'-o',exe],folder))
                        got=run([exe],folder,env|{"PATH":""})
                        assert got.returncode!=0 and not got.stdout and got.stderr.rstrip().endswith(expected),(got.stderr,expected)
                        errors+=1
        for n,patch in ((4097,[]),(4096,[{"op":"add","path":"/-","value":0}])):
            src.write_text(HEADER+f'a={([0]*n)!r}\nprint(p(a,{patch!r}))\n')
            require(run([sys.executable,converter,src,'-o',rust],folder))
            for opt in ('0','3'):
                require(run([rustc,'--edition=2021','-Awarnings','-C','opt-level='+opt,rust,'-o',exe],folder))
                got=run([exe],folder,env|{"PATH":""})
                assert got.returncode!=0 and not got.stdout and b'jsonpatch list exceeds 4096 elements' in got.stderr;caps+=1
        src.write_text('print(1)\n')
        bare=run([sys.executable,converter,src],folder);require(bare)
        src.write_text(HEADER+'print(1)\n')
        inert=run([sys.executable,converter,src],folder);require(inert)
        assert bare.stdout==inert.stdout and b'mod py_jsonpatch' not in inert.stdout
    print(f"PASS jsonpatch: {len(arrays)} array and {len(objects)} object reference cases, {runs} actual success binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {errors} exact error binaries, {caps} dynamic caps, {rejects} atomic rejects, 1 inert import check")

if __name__=='__main__':main()
