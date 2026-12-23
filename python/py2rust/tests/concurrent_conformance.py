#!/usr/bin/env python3
"""Compare the bounded completed Future subset with CPython 3.12.16."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import concurrent.futures as M\nfrom concurrent.futures import Future as F\n"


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
    code = ["a=F()", "b=a", "c=M.Future()"]
    names = ("a", "b", "c")
    identities = {"a": 0, "b": 0, "c": 1}
    vals = {0: None, 1: None}
    next_id = 2
    for _ in range(12):
        n = rng.choice(names)
        k = rng.randrange(5)
        identity = identities[n]
        if k == 0:
            code.append(f"{n}=F()")
            identities[n] = next_id
            vals[next_id] = None
            next_id += 1
        elif k == 1:
            other = rng.choice(names)
            code.append(f"{n}={other}")
            identities[n] = identities[other]
        elif k == 2 and vals[identity] is None:
            v = rng.randint(-(2**127), 2**127-1)
            code.append(f"print({n}.set_result({v}))")
            vals[identity] = v
        elif k == 3 and vals[identity] is not None:
            code.append(f"print({n}.result(), {n}.result())")
        else:
            code.append("print(a is b, b == c, bool(a), bool(b), bool(c))")
    return "\n".join(code)+"\n"


def main():
    assert sys.version_info[:3] == (3, 12, 16)
    rng = random.Random(81)
    fixtures = [
        """import concurrent.futures
from concurrent import futures
from concurrent import futures as X
a=F()
b=a
c=M.Future()
print(bool(a), bool(c), a==c, a is b, b != c)
print(a.set_result(-170141183460469231731687303715884105728), b.result())
a=concurrent.futures.Future()
a.set_result(170141183460469231731687303715884105727)
c.set_result(0)
print(a.result(), b.result(), c.result(), a is not b, a != b)
d=futures.Future()
e=X.Future()
print(d.set_result(71), e.set_result(72), d.result(), e.result())
print(F().set_result(7), F() is F())
""",
        """def arg(n: int) -> int:
    print("arg", n)
    return n
def choice() -> bool:
    print("receiver")
    return False
def score(n: int) -> int:
    a=F()
    alias=a
    c=M.Future()
    (a if choice() else c).set_result(arg(n))
    alias.set_result(c.result()+1)
    print(a.result(), alias.result(), c.result())
    return a.result()
print(score(8))
""",
        """a=F()
b=F()
print(bool(a.set_result(41)), a.result())
print(False and bool(b.result()), True or bool(b.result()))
if False:
    b.result()
    a.set_result(8)
print((a or b) is a, (a and b) is b)
print(a is b is a)
print(a is a is (a if bool(a) else b))
print(b.set_result(a.result()+1) == None, b.result())
print(a.result(), b.result())
""",
        """a=F()
b=a
b.set_result(0)
for i in range(4096):
    a=F()
    a.set_result(i)
    print(a.result())
print(a.result(), b.result(), a is not b)
""",
    ] + [randomized(rng) for _ in range(12)]
    bad = [
        "F(1)", "F(x=1)", "F(*[])", "M.ThreadPoolExecutor()", "M.ProcessPoolExecutor()",
        "M.wait([])", "M.as_completed([])", "a.set_result()", "a.set_result(1,2)",
        "a.set_result(*[1])", "a.set_result(**{})", "a.set_result(result=1)",
        "a.set_result(True)", "a.set_result(1.0)", "a.set_result('x')", "a.set_result(None)",
        "a.set_result([])", "a.set_result(F())", "a.set_result(170141183460469231731687303715884105728)",
        "a.result(0)", "a.result(timeout=0)", "a.result(*[])", "a.cancel()", "a.cancelled()",
        "a.done()", "a.running()", "a.exception()", "a.set_exception(1)", "a.add_done_callback(1)",
        "a.set_running_or_notify_cancel()", "a._result=1", "a._result", "print(a)", "str(a)",
        "print(f'{a}')", "print(a<a)", "print(a==None)", "print(a is 0)", "print(len(a))",
        "x=a.set_result(1)", "x=a.result", "x=F", "a=1", "del a", "M.Future.result(a)",
        "from concurrent.futures import wait", "from concurrent.futures import InvalidStateError",
        "from concurrent import Future", "import concurrent", "from concurrent.futures import Future as print",
        "from concurrent.futures import Future as __builtins__", "__annotations__=F()", "__builtins__=F()",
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
            inp.write_text(PREFIX+"a=F()\n"+statement+"\n")
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:4:" in conv.stderr,(statement,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        invalid=b"concurrent.futures.InvalidStateError: FINISHED"
        pending=b"Future.result() requires completed Future; waiting is unsupported"
        errors=[
            ("a=F()\na.set_result(1)\nprint(a.result())\na.set_result(2)\n",invalid,b"1\n",6),
            ("a=F()\nb=a\nb.set_result(3)\na.set_result(-2)\n",invalid,b"",6),
            ("a=F()\na.set_result(3)\nprint(a.set_result(a.result()))\n",invalid,b"",5),
            ("a=F()\nprint(bool(a))\na.result()\n",pending,b"True\n",5),
            ("print(F().result())\n",pending,b"",3),
        ]
        for code,kind,stdout,line in errors:
            # CPython pending result() would wait indefinitely. Test its documented
            # zero-timeout counterpart instead; it must raise TimeoutError.
            oracle=code.replace(".result()",".result(timeout=0)") if kind==pending else code
            inp.write_text(PREFIX+oracle)
            py=run([sys.executable,str(inp)],path)
            assert py.stdout==stdout and py.returncode
            assert (b"TimeoutError" if kind==pending else b"InvalidStateError: FINISHED") in py.stderr
            inp.write_text(PREFIX+code)
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                rs=run([str(binary)],isolate,True)
                assert rs.returncode==1 and rs.stdout==stdout and kind in rs.stderr and (f"case.py:{line}:").encode() in rs.stderr,(code,rs.stderr)
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections, {len(errors)*2} runtime failure checks")


if __name__=="__main__":
    main()
