#!/usr/bin/env python3
"""Compare the single-threaded Event subset with CPython 3.12.16."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import threading as T\nfrom threading import Event as E\n"


def run(args, cwd, native=False):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    if native:
        env["PATH"] = ""
    return sp.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)


def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace")[-2000:])


def randomized(rng):
    code = ["a=E()", "b=a", "c=T.Event()"]
    names = ("a", "b", "c")
    for _ in range(12):
        n = rng.choice(names)
        k = rng.randrange(6)
        if k == 0:
            code.append(f"{n}=T.Event()")
        elif k == 1:
            code.append(f"{n}={rng.choice(names)}")
        elif k == 2:
            code.append(f"print({n}.set())")
        elif k == 3:
            code.append(f"print({n}.clear())")
        elif k == 4:
            code.append(f"print({n}.is_set())")
        else:
            code.append(f"print({n} is {rng.choice(names)})")
        code.append("print(a.is_set(), b.is_set(), c.is_set(), a is b, b == c)")
    return "\n".join(code)+"\n"


def main():
    assert sys.version_info[:3] == (3, 12, 16)
    rng = random.Random(79)
    fixtures = [
        """a=E()
b=a
c=T.Event()
print(a.is_set(), bool(a), bool(c), a==c, a is b, b != c)
print(a.set(), b.is_set(), c.is_set())
print(a.set(), b.is_set(), c.is_set())
print(b.clear(), a.is_set(), c.is_set())
print(b.clear(), a.is_set(), c.is_set())
b.set()
a=E()
print(a.is_set(), b.is_set(), a is not b, a != b)
print(E().is_set(), E().set(), T.Event().clear(), E() is E())
""",
        """def run(n: int) -> bool:
    a=E()
    b=a
    c=E()
    for i in range(n):
        (a if i % 2 == 0 else c).set()
        print(a.is_set(), b.is_set(), c.is_set())
        (b if i % 2 == 0 else c).clear()
        print(a.is_set(), b.is_set(), c.is_set())
    return a is b
print(run(16))
""",
        """a=E()
b=E()
print(bool(a.set()), a.is_set(), bool(b.clear()), b.is_set())
print(False and a.is_set(), True or a.is_set())
if bool(a):
    print(a.is_set())
print((a or b) is a, (a and b) is b)
print(a is b is a)
print(a is a is (a if a.is_set() else b))
print(a.set() == None, a.clear() != None, a.is_set())
while not a.is_set():
    a.set()
print(a.is_set(), bool(a))
""",
        """a=E()
b=a
for i in range(4000):
    a.set()
    b.clear()
print(a.is_set(), b.is_set(), bool(a), a is b)
for i in range(1000):
    a=E()
    a.set()
print(a.is_set(), b.is_set(), a is not b)
""",
    ] + [randomized(rng) for _ in range(12)]
    bad = [
        "E(1)", "E(flag=True)", "E(*[])", "T.Thread()", "T.Lock()", "T.RLock()", "T.Condition()",
        "T.Semaphore()", "T.Barrier(2)", "T.current_thread()", "a.wait()", "a.wait(1)", "a.wait(timeout=0)",
        "a.isSet()", "a.set(1)", "a.set(flag=True)", "a.set(*[])", "a.clear(1)", "a.clear(**{})",
        "a.is_set(1)", "a.is_set(x=True)", "a.is_set(*[])", "a._flag", "a._flag=True",
        "print(a)", "str(a)", "print(f'{a}')", "print(a< a)", "print(a == None)", "print(a is None)",
        "print(a==True)", "print(a is 0)", "print(len(a))", "x=a.set", "x=a.set()", "x=a.clear()",
        "x=E", "a=1", "from threading import Thread", "from threading import Event as print",
        "from threading import Event as __builtins__", "__annotations__=E()", "__builtins__=E()",
        "del a", "T.Event.set(a)", "a.is_set().set()", "a.set().is_set()", "print(T.Event)"
    ]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"; binary=path/"binary"
        isolate=path/"isolated"; isolate.mkdir()
        total=0
        for code in fixtures:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path); checked(py)
            assert not py.stderr
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True); checked(actual)
                assert actual.stdout==py.stdout,(code,actual.stdout,py.stdout)
                assert not actual.stderr
            total+=len(py.stdout)
        for statement in bad:
            inp.write_text(PREFIX+"a=E()\n"+statement+"\n")
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:4:" in conv.stderr,(statement,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections")


if __name__=="__main__":
    main()
