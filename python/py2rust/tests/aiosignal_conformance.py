"""Pinned aiosignal/FrozenList differential proof, no sockets or arbitrary user input."""
import argparse,hashlib,os,pathlib,random,re,stat,subprocess,sys,tempfile,zipfile
PINS={
"aiosignal-1.4.0-py3-none-any.whl":"053243f8b92b990551949e63930a839ff0cf0b0ebbe0597b0f3fb19e1a0fe82e",
"frozenlist-1.8.0-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl":"494a5952b1c597ba44e0e78113a7266e656b9794eec897b19ead706bd7074383",
"typing_extensions-4.16.0-py3-none-any.whl":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"}
HEAD='import asyncio as A\nfrom aiosignal import Signal as S\n'
BODY='async def cb(x:int)->None:\n print(x)\n await A.sleep(0)\n print(x+1)\n'
START='s=S("demo")\ns.append(cb)\n'
END='s.freeze()\nA.run(s.send(7))\n'
POSITIVE=HEAD+BODY+'s=S("demo")\nprint(len(s),s.frozen)\ns.append(cb)\nprint(len(s),s.frozen)\ns.freeze()\nprint(s.frozen)\ns.freeze()\nprint(A.run(s.send(7)))\nA.run(s.send(-1000000))\nA.run(s.send(+1000000))\n'
EXPECTED=b'0 False\n1 False\nTrue\n7\n8\nNone\n-1000000\n-999999\n1000000\n1000001\n'
BASE=HEAD+BODY+START+END
CASES=[
HEAD+'print(S("demo"))\n',
HEAD+BODY+'s=S("demo")\nA.run(s.send(7))\n',
HEAD+BODY+'s=S("demo")\ns.freeze()\ns.append(cb)\nA.run(s.send(7))\n',
HEAD+BODY+START+'s.append(cb)\n'+END,
HEAD+BODY+START+'s.freeze()\ns.append(cb)\nA.run(s.send(7))\n',
BASE+'print(s)\n',BASE+'t=s\n',BASE+'s.clear()\n',BASE+'s.send(7)\n',BASE+'A.run(s.send(7),s.send(8))\n',
BASE+'A.run(s.send(x=7))\n',BASE+'A.run(s.send(True))\n',BASE+'A.run(s.send(1.0))\n',BASE+'A.run(s.send(1+2))\n',
BASE+'A.run(s.send(1000001))\n',BASE+'A.run(s.send(-1000001))\n',BASE+'A.run(s.send(--1))\n',
BASE+'A.run(s.send(open("MUST_NOT_EXIST","w").write("x")))\n',
BASE+'print(s.frozen, s.frozen, s.frozen)\n',BASE+'print(s.frozen,end="")\n',
BASE+'print(A.run(s.send(7)),len(s))\n',BASE+'s.freeze(1)\n', BASE+'s.freeze(owner="demo")\n',
BASE.replace('S("demo")','S(owner="demo")'),BASE.replace('S("demo")','S(None)'), BASE.replace('S("demo")','S("é")'), BASE.replace('S("demo")','S("a"*5)'),
BASE.replace('S("demo")','S('+repr('x'*129)+')'), BASE.replace('S("demo")','S("a\\n")'),
BASE.replace('s.append(cb)','s.append(lambda x:x)'),BASE.replace('s.append(cb)','s.append(cb())'),
BASE.replace('s.append(cb)','s.append(print)'),BASE.replace('s.append(cb)','s.append(receiver=cb)'),
BASE.replace('await A.sleep(0)','await A.sleep(1)'),BASE.replace('await A.sleep(0)','await A.sleep(False)'),
BASE.replace('await A.sleep(0)','await A.sleep(delay=0)'),BASE.replace('print(x+1)','print(x+1000001)'),
BASE.replace('print(x+1)','print(x*2)'),BASE.replace('print(x+1)','print(1+x)'),BASE.replace('print(x+1)','print("x",x)'),
BASE.replace('print(x+1)','print(x,end="")'),BASE.replace('print(x+1)','print(open("MUST_NOT_EXIST","w"))'),
BASE.replace('print(x+1)','return None'),BASE.replace('x:int','x:float'),BASE.replace('x:int','x:int=0'),
BASE.replace('x:int','x:int,/'),BASE.replace('x:int','x:int,y:int'),BASE.replace('->None','->int'),
BASE.replace('x:int','x'),BASE.replace('async def','def'),BASE.replace('async def cb','@S\nasync def cb'),
BASE.replace('s=S("demo")','print=S("demo")').replace('s.append','print.append'),
BASE.replace('s=S("demo")','s=S("demo")\nt=S("demo")'),BASE+'def late()->None:\n pass\n',
BASE+'__builtins__=1\n',BASE+'int=1\n',BASE+'len=1\n',
'from aiosignal import *\n', 'from aiosignal import FrozenList\n','import aiosignal as print\n','from aiosignal import Signal as len\n',
BASE+'s.freeze()\n'*16,BASE+'A.run(s.send(2))\n'*16,
]
def run(args,cwd,env=None):
    return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=180)
def sha(b):return hashlib.sha256(b).hexdigest()
def compare_ref(root,ref,src):
    path=root/'test.py';path.write_text(src)
    # Only the hand-generated trusted positive fixtures are executed in the actual reference.
    p=run([sys.executable,'-I','-c','import sys,runpy;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name="__main__")',ref,path],root)
    return p
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--wheel-dir',required=True,type=pathlib.Path);parser.add_argument('--rustc',required=True,type=pathlib.Path);args=parser.parse_args()
    converter=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=args.rustc.resolve()
    with tempfile.TemporaryDirectory(prefix='aor-aiosignal-') as name:
        d=pathlib.Path(name);ref=d/'reference';ref.mkdir();members=0
        for fname,pin in PINS.items():
            w=args.wheel_dir/fname;assert sha(w.read_bytes())==pin
            with zipfile.ZipFile(w) as z:
                for i in z.infolist():
                    if i.is_dir():continue
                    path=pathlib.PurePosixPath(i.filename)
                    assert not path.is_absolute() and '..' not in path.parts and not stat.S_ISLNK(i.external_attr>>16)
                    f=ref.joinpath(*path.parts);assert not f.exists()
                    f.parent.mkdir(parents=True,exist_ok=True);data=z.read(i);f.write_bytes(data);assert f.read_bytes()==data;members+=1
        check=run([sys.executable,'-I','-c','import sys;sys.path.insert(0,sys.argv[1]);import aiosignal,frozenlist,importlib.metadata as m;assert aiosignal.__version__=="1.4.0" and frozenlist.__version__=="1.8.0";assert m.version("typing-extensions")=="4.16.0";assert all(x.__file__.startswith(sys.argv[1]) for x in (aiosignal,frozenlist))',ref],d); assert check.returncode==0,check.stderr
        rng=random.Random(285);cases=[POSITIVE]
        for j in range(12):
            head='import asyncio as A\nimport aiosignal as M\n' if j%2 else HEAD
            ctor='M.Signal' if j%2 else 'S'
            delta=rng.randint(-1000000,1000000);second='-' if j%3==0 else '+'
            cb='async def cb(x:int)->None:\n print(x)\n await A.sleep(0)\n print(x'+second+repr(delta)+')\n'
            v=[-1000000,0,1000000]+[rng.randint(-1000000,1000000) for _ in range(13)]
            src=head+cb+f's={ctor}({repr("" if j==0 else "x"*128 if j==1 else "owner")})\nprint(s.frozen,len(s))\ns.append(cb)\ns.freeze()\n'
            src+=''.join(('print(A.run(s.send('+str(x)+')))\n') if k%2 else ('A.run(s.send('+str(x)+'))\n') for k,x in enumerate(v))
            cases.append(src)
        # Direct aliases, no-yield callback, maximum operations, and idempotent freeze boundary.
        cases.extend([
            'from asyncio import run as go, sleep as pause\nfrom aiosignal import Signal as Sig\nasync def recv(v:int)->None:\n print(v)\ns=Sig("")\ns.append(recv)\ns.freeze()\nprint(go(s.send(-0)))\n',
            'import asyncio\nimport aiosignal\nasync def cb(x:int)->None:\n print(x-1000000)\n await asyncio.sleep(0)\n print(x+1000000)\n await asyncio.sleep(0)\n print(x)\n await asyncio.sleep(0)\n print(x--1000000)\n print(x+-1000000)\ns=aiosignal.Signal("owner")\ns.append(cb)\n'+'s.freeze()\n'*16+'print(s.frozen,len(s))\nasyncio.run(s.send(-1000000))\n',
        ])
        cases+=[HEAD+BODY+START+'print(len(s),s.frozen)\nA.run(s.send(0))\n']
        allout=bytearray();bins=0
        env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
        for i,src in enumerate(cases):
            expect=compare_ref(d,ref,src)
            bad=i==len(cases)-1
            if bad:assert expect.returncode!=0 and b'RuntimeError: Cannot send non-frozen signal.' in expect.stderr
            else:assert expect.returncode==0 and not expect.stderr,(i,expect.stderr)
            if i==0:assert expect.stdout==EXPECTED
            path=d/'test.py';rs=d/'native.rs';binary=d/'native'
            tr=run([sys.executable,'-I',converter,path,'-o',rs],d);assert tr.returncode==0,tr.stderr
            assert b'mod py_aiosignal {' in rs.read_bytes() and b'py_signal.append' in rs.read_bytes() and b'py_asyncio::run(py_signal.send(' in rs.read_bytes()
            for opt in ([],['-O']):
                build=run([rustc,'--edition=2021',rs,*opt,'-o',binary],d);assert build.returncode==0,build.stderr[:4000]
                got=run([binary],d,env);bins+=1;assert got.stdout==expect.stdout,(i,got.stdout,expect.stdout)
                if bad:assert got.returncode==1 and b'RuntimeError: Cannot send non-frozen signal.' in got.stderr
                else:assert got.returncode==0 and not got.stderr,got.stderr
                allout.extend(got.stdout)
        for i,src in enumerate(CASES):
            path=d/'test.py';path.write_text(src);target=d/'preserve.rs'
            for mode in ('stdout','fresh','overwrite'):
                target.unlink(missing_ok=True)
                if mode=='overwrite':target.write_bytes(b'old')
                out=run([sys.executable,'-I',converter,path,*(['-o',target] if mode!='stdout' else [])],d)
                assert out.returncode!=0 and not out.stdout.strip(),(i,mode,src,out.stdout[:80],out.stderr[:180])
                assert re.search(rb'test\.py:[1-9][0-9]*:[1-9][0-9]*',out.stderr),(i,mode,out.stderr[:180])
                assert (target.read_bytes()==b'old') if mode=='overwrite' else not target.exists()
                assert not (d/'MUST_NOT_EXIST').exists()
        p=d/'test.py';p.write_text('print(1)\n');a=run([sys.executable,'-I',converter,p],d)
        for h in ('import aiosignal\n','import aiosignal as S\n','from aiosignal import Signal as S\n'):
            p.write_text(h+'print(1)\n');b=run([sys.executable,'-I',converter,p],d)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_aiosignal {' not in b.stdout
        print(f'PASS pins={members} source_cases={len(cases)} actual_bins={bins} stdout_bytes={len(allout)} sha256={sha(allout)} atomics={len(CASES)*3} unused=3')
if __name__=='__main__':main()
