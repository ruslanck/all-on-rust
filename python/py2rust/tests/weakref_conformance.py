#!/usr/bin/env python3
"""CPython differential of bounded array weakref lifetime/ownership; synthetic fixtures only."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RUSTC=os.environ.get("RUSTC","rustc")

def run(args,cwd,native=False):
    env=os.environ.copy()
    for k in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE"):
        env.pop(k,None)
    if native:
        env["PATH"]=""
    return sp.run(args,cwd=cwd,env=env,capture_output=True,timeout=120)

def checked(r):
    assert r.returncode==0,(r.args,r.stderr.decode(errors="replace")[-2000:])

PREFIX="import array as A\nimport weakref as W\nfrom weakref import ref as R\n"

def random_case(rng):
    # Three fixed strong slots (arrays), three weak slots, three optional
    # strong slots. Track initialized names to avoid undefined behavior.
    strong=["a","b","c"]; refs=["r","s","t"]; holds=["x","y","z"]
    live=set(strong+refs+holds)
    code=["a=A.array('B')","b=a","c=A.array('B')",
          "r=R(a)","s=R(b)","t=R(c)","x=r()","y=x","z=t()"]
    for _ in range(12):
        action=rng.randrange(9)
        sb=[n for n in strong if n in live]
        rb=[n for n in refs if n in live]
        hb=[n for n in holds if n in live]
        if action==0:
            dst=rng.choice(strong)
            code.append(f"{dst}=A.array('B')")
            live.add(dst)
        elif action==1 and sb:
            dst=rng.choice(strong)
            code.append(f"{dst}={rng.choice(sb)}")
            live.add(dst)
        elif action==2 and sb:
            code.append(f"{rng.choice(sb)}.append({rng.randrange(256)})")
        elif action==3:
            dst=rng.choice(refs)
            obj=rng.choice(sb+["A.array('B')"])
            code.append(f"{dst}={rng.choice(['W.ref','R'])}({obj})")
            live.add(dst)
        elif action==4 and rb:
            dst=rng.choice(refs)
            code.append(f"{dst}={rng.choice(rb)}")
            live.add(dst)
        elif action==5 and rb:
            dst=rng.choice(holds)
            code.append(f"{dst}={rng.choice(rb)}()")
            live.add(dst)
        elif action==6 and hb:
            dst=rng.choice(holds)
            code.append(f"{dst}={rng.choice(hb)}")
            live.add(dst)
        elif action==7 and live:
            dst=rng.choice(sorted(live))
            code.append(f"del {dst}")
            live.remove(dst)
        if action==8 or rng.random()<0.45:
            sb=[n for n in strong if n in live]; rb=[n for n in refs if n in live]; hb=[n for n in holds if n in live]
            opts=[f"{n}()" for n in rb]+hb
            for opt in opts:
                fields=[f"{opt} is None",f"None is not {opt}",f"bool({opt})"]
                if rb: fields.append(f"bool({rng.choice(rb)})")
                if sb: fields.extend([f"{opt} is {rng.choice(sb)}",f"{rng.choice(sb)} is not {opt}"])
                if opts: fields.append(f"{opt} is {rng.choice(opts)}")
                code.append("print("+", ".join(fields)+")")
    return "\n".join(code)+"\n"

def main():
    assert sys.version_info[:3]==(3,12,16)
    rng=random.Random(77)
    fixtures=[
        """a=A.array('B')
b=a
r=R(a)
s=R(a)
print(r() is a, a is s(), bool(r()), bool(r))
a.append(1)
print(bool(r()), r() is s())
x=r()
y=x
del a
del b
del x
print(y is s(), r() is not None, bool(r()))
del y
print(r() is None, r() is s(), bool(r()), bool(r))
print(R(A.array('B'))() is None)
""",
        """a=A.array('B')
r=R(a)
s=R(a)
a=A.array('B')
print(r() is None, s() is None)
t=R(a)
x=t()
a.append(255)
print(bool(x))
y=x
x=r()
del a
print(t() is not None)
x=y
del y
print(t() is x)
x=r()
print(t() is None)
""",
        """def test(n: int) -> bool:
    a=A.array('B')
    r=R(a)
    for i in range(n):
        b=a
        a=A.array('B')
        print(r() is b, r() is a)
        del b
        print(r() is None)
        r=R(a)
    x=r()
    del a
    print(x is r(), bool(x or r()), bool(x and r()))
    del x
    return r() is None
print(test(7))
""",
        """a=A.array('B')
r=R(a)
s=R(A.array('B'))
x=r() if True else s()
y=s()
print(x is a, y is None, bool(x or y), bool(x and y))
a.append(0)
print(bool(x or y), bool(x and y))
del a
print(r() is x)
del x
print(r() is None)
""",
    ]+[random_case(rng) for _ in range(12)]
    bad=["W.ref()", "W.ref(a,None)", "W.ref(a, callback=None)", "W.ref(object=a)", "W.ref(*[1])",
         "W.ref(17)", "W.ref([])", "W.ref('a')", "W.ref(None)", "W.ref(r())",
         "W.proxy(a)", "W.getweakrefcount(a)", "W.getweakrefs(a)", "W.finalize(a)",
         "r(1)", "r(x=1)", "print(r)", "print(r())", "str(r)", "str(r())", "len(r())",
         "print(r==r)", "print(r is r)", "print(r()==None)", "print(r() is 1)",
         "print(r() is None is r())", "r().append(2)", "r().tobytes()",
         "del missing", "del a, r", "del a[0]", "x=1; del x", "a=2", "r=R"]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"; binary=path/"binary"
        isolate=path/"isolated";isolate.mkdir()
        # Direct actual emitted programs, both debug and optimized.
        total=0
        for code in fixtures:
            inp.write_text(PREFIX+code)
            expected=run([sys.executable,str(inp)],path);checked(expected)
            assert not expected.stderr
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True); checked(actual)
                assert actual.stdout==expected.stdout,(code,actual.stdout,expected.stdout)
                assert not actual.stderr
            total+=len(expected.stdout)
        for statement in bad:
            inp.write_text(PREFIX+"a=A.array('B')\nr=R(a)\n"+statement+"\n")
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:6:" in conv.stderr,(statement,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        # Deleting a previously deleted variable is a runtime failure, exactly
        # at the second del; source deletion must not require Python.
        for code,kind in [("a=A.array('B')\nr=R(a)\ndel a\nprint(r() is None)\ndel a\n",b"NameError"),
                          ("def f() -> None:\n    a=A.array('B')\n    r=R(a)\n    del a\n    print(r() is None)\n    del a\nf()\n",b"UnboundLocalError"),
                          ("a=A.array('B')\nr=R(a)\ndel r\nprint(bool(r()))\n",b"NameError"),
                          ("def f() -> None:\n    a=A.array('B')\n    r=R(a)\n    h=r()\n    del h\n    print(bool(h))\nf()\n",b"UnboundLocalError")]:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path); assert py.returncode and kind in py.stderr
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                rs=run([str(binary)],isolate,True)
                assert rs.returncode==1 and rs.stdout==py.stdout and kind in rs.stderr,(code,rs.stderr)
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections, 8 runtime failure checks")

if __name__=="__main__":
    main()
