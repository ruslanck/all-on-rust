"""Pinned addict 2.4.0 reference-only comparison with actual Rust binaries."""
import argparse, hashlib, os, pathlib, random, shutil, subprocess, sys, tempfile

WHEEL_SHA = "249bb56bbfd3cdc2a004ea0ff4c2b6ddc84d53bc2194761636eb314d5cfa5dfc"
PREFIX = """import addict
import addict as A
from addict import Dict as D
"""
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=pathlib.Path, required=True)
    parser.add_argument("--converter", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1]/"py2rust.py")
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    assert sys.version_info[:3] == (3,12,16) and sys.platform == "linux"
    wheel = args.reference.resolve()
    assert wheel.name == "addict-2.4.0-py3-none-any.whl" and hashlib.sha256(wheel.read_bytes()).hexdigest() == WHEEL_SHA
    converter = args.converter.resolve()
    rustc = pathlib.Path(shutil.which(args.rustc)).resolve()
    env = {"PATH":"", "LC_ALL":"C.UTF-8"}
    python_env = dict(env, PYTHONPATH=str(wheel), PYTHONUTF8="1")
    def run(cmd, d, e=env):
        return subprocess.run(list(map(str,cmd)), cwd=d, env=e, stdin=subprocess.DEVNULL, capture_output=True, timeout=100)
    runs = stdout = atomic = runtime = unused = 0
    with tempfile.TemporaryDirectory(prefix="aor-addict-") as tmp:
        d=pathlib.Path(tmp);path=d/"test.py";rs=d/"test.rs"
        def both(source, error=None):
            nonlocal runs,stdout,runtime
            path.write_text(PREFIX+source,encoding="utf-8")
            t=run([sys.executable,converter,path,"-o",rs],d)
            assert t.returncode==0,(source[:300],t.stderr)
            assert b"mod py_addict" in rs.read_bytes()
            ref=run([sys.executable,"-S",path],d,python_env)
            if error: assert ref.returncode != 0 and b"ZeroDivisionError" in ref.stderr,ref.stderr
            else: assert ref.returncode==0 and not ref.stderr,ref.stderr
            for name,flags in (("debug",[]),("opt",["-O"])):
                exe=d/name
                b=run([rustc,"--edition=2021",*flags,rs,"-o",exe],d,dict(env,PATH=os.environ.get("PATH","")))
                assert b.returncode==0,b.stderr
                got=run([exe],d)
                if error:
                    assert got.returncode !=0 and error in got.stderr and got.stdout==ref.stdout,(got,ref)
                    runtime+=1
                else:
                    assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(source[:200],got,ref)
                    runs+=1;stdout+=len(got.stdout)
        both('''def value(n: int) -> int:
    print("value", n)
    return n
print(D({"a":value(1), "b":value(2), "a":value(3)}).a)
print(A.Dict({"a":value(4),"b":value(5)}).b)
n=8
z=addict.Dict({"x":n, "Y_2":-n}).Y_2
alias=z
z=42
print(alias,z)
print(D({"a":D({"x":value(6)}).x, "b":value(7)}).a)
print(D({"a":-170141183460469231731687303715884105728}).a)
print(D({"a":+170141183460469231731687303715884105727}).a)
print(False and bool(D({"a":1//0}).a))
print(True or bool(D({"a":1//0}).a))
if False:
    print(D({"a":1//0}).a)
''')
        rng=random.Random(133)
        keys=["a","A","b","Z","hello_4","n9","class_","from_","a"*64]
        for batch in range(12):
            source=""
            for i in range(48):
                pairs=[(rng.choice(keys),rng.choice((-(1<<127),(1<<127)-1,0,1,-1,rng.randrange(-100000,100000)))) for j in range(rng.randrange(1,24))]
                literal="{"+",".join(f"{key!r}:{val!r}" for key,val in pairs)+"}"
                source+=f"print({rng.choice(('D','A.Dict','addict.Dict'))}({literal}).{rng.choice(pairs)[0]})\n"
            both(source)
        both("print(D({"+",".join(f"'k{i}':{i}" for i in range(4096))+"}).k4095)\n")
        both("print(D({"+",".join(f"'a':{i}" for i in range(4096))+"}).a)\n")
        both("def value(n:int)->int:\n    return n\nprint(D({"+",".join(f"'a':value({i})" for i in range(4096))+"}).a)\n")
        both("def value(n:int)->int:\n    print(n)\n    return n\nprint(D({'a':value(1),'b':1//0,'a':value(2)}).a)\n",b"division by zero")
        both("print(D({'a':1//0,'a':2}).a)\n",b"division by zero")
        bad=["x=D({'a':1})","D({'a':1})","print(D)","print(D().a)","print(D({}).a)",
             "print(D({'a':1},{'b':2}).a)","print(D(a=1).a)","print(D(*[{'a':1}]).a)",
             "print(D({'a':1},**{}).a)","print(D({**{'a':1}}).a)","print(D([('a',1)]).a)",
             "print(D({1:2}).a)","print(D({'a':True}).a)","print(D({'a':'b'}).a)",
             "print(D({'a':1.0}).a)","print(D({'a':1j}).a)","print(D({'a':None}).a)",
             "print(D({'a':[1]}).a)","print(D({'a':{'b':2}}).a)","x='a'\nprint(D({x:1}).a)",
             "print(D({'a':1}).b)", "print(D({'a':1})['a'])","D({'a':1}).a=2",
             "del D({'a':1}).a","D({'a':1}).a()","print(D({'a':1}).__class__)",
             "print(D({'a':1,'__parent':2}).a)","print(D({'a':1,'é':2}).a)",
             "print(D({'a':1,'class':2}).a)","print(D({'a':1,'a-b':2}).a)",
             "print(D({'a':1,'"+'a'*65+"':2}).a)", "print(D({'a':1,'_x':2}).a)",
             "print(D({"+",".join("'a':1" for _ in range(4097))+"}).a)",
             "print(D({'a':170141183460469231731687303715884105728}).a)",
             "from addict import *","from addict import other","from addict.addict import Dict",
             "import addict as print","from addict import Dict as __annotations__",
             "from addict import Dict as _D","D=2","A=2","D(open('MUST_NOT_EXIST','w')).a"]
        for reserved in ("clear","copy","deepcopy","freeze","fromkeys","get","items","keys","pop","popitem","setdefault","to_dict","unfreeze","update","values"):
            bad.extend([f"print(D({{{reserved!r}:1}}).{reserved})",f"print(D({{'a':1,{reserved!r}:2}}).a)"])
        for src in bad:
            path.write_text(PREFIX+src+"\n");rs.write_bytes(b"old")
            for flags in ([],["-o",rs]):
                t=run([sys.executable,converter,path,*flags],d)
                assert t.returncode!=0 and not t.stdout and b"error:" in t.stderr and rs.read_bytes()==b"old" and not (d/"MUST_NOT_EXIST").exists(),(src[:100],t.stderr)
                atomic+=1
        path.write_text("print(1)\n");plain=run([sys.executable,converter,path],d)
        for imp in ("import addict\n","import addict as A\n","from addict import Dict\n","from addict import Dict as D\n"):
            path.write_text(imp+"print(1)\n");got=run([sys.executable,converter,path],d)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b"mod py_addict" not in got.stdout
            unused+=1
    print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),"576 randomized literal mappings; exact CPython output from real Rust debug/optimized")
if __name__=="__main__":main()
