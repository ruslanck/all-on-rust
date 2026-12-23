#!/usr/bin/env python3
"""Compare bounded queue.SimpleQueue against CPython; synthetic fixtures only."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import queue as Q\nfrom queue import SimpleQueue as S\n"

def run(args, cwd, native=False):
    env = os.environ.copy()
    for k in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(k, None)
    if native:
        env["PATH"] = ""
    return sp.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)

def checked(run_result):
    assert run_result.returncode == 0, (run_result.args, run_result.stderr.decode(errors="replace")[-2000:])

def random_case(rng):
    # Reference occupancy model used to generate valid acyclic alias graphs.
    names = ["a", "b", "c"]
    code = ["a=S()", "b=a", "c=S()"]
    identities = {"a": 0, "b": 0, "c": 1}
    sizes = {0: 0, 1: 0}
    next_id = 2
    for _ in range(12):
        n = rng.choice(names)
        kind = rng.randrange(6)
        ident = identities[n]
        if kind == 0:
            code.append(f"{n}=Q.SimpleQueue()")
            identities[n] = next_id
            sizes[next_id] = 0
            next_id += 1
        elif kind == 1:
            source = rng.choice(names)
            code.append(f"{n}={source}")
            identities[n] = identities[source]
        elif kind <= 3:
            code.append(f"print({n}.put({rng.randint(-(2**127), 2**127-1)}))")
            sizes[ident] += 1
        elif kind == 4 and sizes[ident]:
            code.append(f"print({n}.get_nowait())")
            sizes[ident] -= 1
        else:
            code.append("print(a.empty(), b.empty(), c.empty())")
        code.append(f"print({n}.empty(), bool({n}))")
    return "\n".join(code)+"\n"

def main():
    assert sys.version_info[:3] == (3, 12, 16)
    rng = random.Random(78)
    fixtures = [
        """a=S()
b=a
c=Q.SimpleQueue()
print(bool(a), bool(c), a.empty(), c.empty())
print(a.put(1), b.put(-2), a.empty())
print(b.get_nowait(), a.get_nowait(), b.empty())
a.put(5)
a=Q.SimpleQueue()
print(a.empty(), b.empty(), b.get_nowait(), b.empty())
print(S().empty(), S().put(7))
""",
        """def run(n: int) -> int:
    q=S()
    alias=q
    for i in range(n):
        print(q.put(i))
    q.put(alias.get_nowait())
    print(q.empty(), alias.empty())
    if not q.empty():
        print(alias.get_nowait(), q.get_nowait())
    print(q.get_nowait())
    r=alias
    print(r.empty(), bool(r or S()))
    return 17
print(run(4))
""",
        """q=S()
for i in range(4096):
    q.put(i)
print(q.empty())
for i in range(2048):
    print(q.get_nowait())
for i in range(4096,6144):
    q.put(i)
for i in range(2048,6144):
    print(q.get_nowait())
print(q.empty(), bool(q))
q.put(1)
print(q.get_nowait(), q.empty())
""",
        """q=S()
print(False and q.empty(), True or q.empty())
if False:
    q.get_nowait()
q.put(-170141183460469231731687303715884105728)
q.put(170141183460469231731687303715884105727)
print(q.get_nowait(), q.get_nowait(), q.empty())
q.put(21)
q.put(22)
print(q.put(q.get_nowait()), q.get_nowait(), q.get_nowait(), q.empty())
""",
    ] + [random_case(rng) for _ in range(12)]
    bad = ["S(1)", "S(maxsize=3)", "Q.Queue()", "Q.PriorityQueue()", "Q.LifoQueue()",
           "q.put()", "q.put(1,False)", "q.put(1, timeout=3)", "q.put(item=1)", "q.put(*[1])",
           "q.put(True)", "q.put('x')", "q.put(1.0)", "q.put([])", "q.put(None)",
           "q.put(S())", "q.put(170141183460469231731687303715884105728)",
           "q.get_nowait(0)", "q.get_nowait(timeout=3)", "q.empty(1)", "q.empty(a=True)",
           "q.get()", "q.put_nowait(1)", "q.qsize()", "q.task_done()", "q.join()",
           "print(q)", "str(q)", "print(q==q)", "print(q is q)", "print(len(q))",
           "from queue import Empty", "from queue import SimpleQueue as print", "r=S", "q=1",
           "x=q.put(1)", "del q"]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"; binary=path/"binary"
        isolate=path/"isolated"; isolate.mkdir()
        total=0
        for code in fixtures:
            inp.write_text(PREFIX+code)
            expected=run([sys.executable,str(inp)],path); checked(expected)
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
            inp.write_text(PREFIX+"q=S()\n"+statement+"\n")
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:4:" in conv.stderr,(statement,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        errors=[
            ("q=S()\nprint(q.empty())\nq.get_nowait()\n", b"queue.Empty", True, b"True\n", 5),
            ("q=S()\nq.put(1)\nprint(q.get_nowait())\nq.get_nowait()\n", b"queue.Empty", True, b"1\n", 6),
            ("print(S().get_nowait())\n", b"queue.Empty", True, b"", 3),
            ("q=S()\nfor i in range(4096):\n    q.put(i)\nprint(q.empty())\nq.put(1)\n",
             b"SimpleQueue subset limit: at most 4096 pending values", False, b"False\n", 7),
        ]
        for code,kind,python_fails,stdout,line in errors:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path)
            assert py.stdout==stdout,(code,py.stdout)
            if python_fails: assert py.returncode and kind in py.stderr
            else: checked(py)
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                rs=run([str(binary)],isolate,True)
                assert rs.returncode==1 and rs.stdout==stdout and kind in rs.stderr and (f"case.py:{line}:").encode() in rs.stderr,(code,rs.stderr)
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections, {len(errors)*2} runtime failure checks")

if __name__=="__main__":
    main()
