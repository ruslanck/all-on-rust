#!/usr/bin/env python3
"""Compare the bounded single-task asyncio subset with CPython 3.12.16."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import asyncio as A\nfrom asyncio import sleep as pause, run as go\n"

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
    code = ["async def work(n: int) -> int:", "    total=0", "    for i in range(n):"]
    for k in range(6):
        n = rng.randrange(-8,9)
        op = rng.randrange(3)
        if op == 0:
            code.extend(["        await pause(0)", f"        total += i + ({n})"])
        elif op == 1:
            code.extend([f"        if i % 2 == {rng.randrange(2)}:", "            await A.sleep(0)", f"            total += ({n})"])
        else:
            code.extend(["        print(await pause(0))", f"        total += ({n})"])
    code += ["    return total", "print(go(work(0)))", f"print(A.run(work({rng.randrange(2,7)})))"]
    return "\n".join(code)+"\n"

def main():
    assert sys.version_info[:3] == (3,12,16)
    rng = random.Random(80)
    fixtures = [
        """def arg(n: int) -> int:
    print("arg", n)
    return n
async def job(a: int, b: int, /) -> int:
    print("start", a, b)
    await pause(0)
    print("end", a, b, await A.sleep(0))
    return a + b
print(go(job(arg(2),arg(-5))))
print(A.run(job(7,8)))
""",
        """async def nop() -> None:
    print("start")
    await pause(0)
    if not bool(await pause(0)):
        print("false")
    print(await A.sleep(0) == None, await A.sleep(0) != None)
    print(f"result={await pause(0)}")
    return await pause(0)
print(go(nop()),go(nop()))
""",
        """async def echo(a: str, b: bytes, flag: bool, v: float, z: complex) -> str:
    await pause(0)
    print(a,b,flag,v,z)
    if flag:
        return a + "!"
    return a
print(A.run(echo("тест", b"\\x00", True, 2.0, 3j)))
print(A.run(echo("",b"",False,-3.25,2+1j)))
""",
        """from threading import Event
async def flags(n: int) -> bool:
    a=Event()
    b=a
    for i in range(n):
        b.set()
        await A.sleep(0)
        if not a.is_set():
            return False
        a.clear()
        if i == 2:
            continue
        if b.is_set():
            return False
    return True
print(go(flags(16)))
""",
        """async def many(n: int) -> int:
    s=0
    while n>0:
        await pause(0)
        s+=1
        n-=1
    return s
print(go(many(4096)))
print(go(many(0)))
""",
        """async def identity(n: int) -> int:
    return n
async def idle() -> None:
    pass
print(go(identity(-170141183460469231731687303715884105728)))
print(go(identity(170141183460469231731687303715884105727)))
print(go(idle()))
print(False and bool(go(idle())), True or bool(go(idle())))
for i in range(20):
    print(go(identity(i)))
""",
    ]+[randomized(rng) for _ in range(10)]
    standard = PREFIX+"async def job() -> int:\n    await pause(0)\n    return 7\n"
    bad = [standard+stmt+"\n" for stmt in (
        "job()", "c=job()", "A.run(job)", "A.run(7)", "go(job(1))", "go(job(), debug=True)",
        "go(job(), job())", "go()", "A.sleep(0)", "A.create_task(job())", "A.gather(job())",
        "A.get_event_loop()", "A.get_running_loop()", "A.ensure_future(job())", "x=pause",
        "await pause(0)", "from asyncio import Task", "import asyncio as print",
        "from asyncio import run as __builtins__", "print(job)", "job=1",
        "x = go(job())\nasync def later() -> None:\n    pass",
    )]
    for expr in ("A.sleep(1)", "A.sleep(0.0)", "A.sleep(False)", "A.sleep(True)",
                 "A.sleep(-0)", "A.sleep(0, result=7)", "A.sleep(delay=0)", "A.sleep()",
                 "A.sleep(*[0])", "A.sleep(0, 0)", "job()", "A.run(job())", "pause", "7"):
        bad.append(PREFIX+"async def job() -> None:\n    await "+expr+"\n")
    bad += [PREFIX+snippet+"\n" for snippet in (
        "async def f() -> None:\n    x=await pause(0)",
        "async def f() -> None:\n    x=pause(0)",
        "async def f() -> None:\n    async for x in range(1):\n        pass",
        "async def f() -> None:\n    async with pause(0):\n        pass",
        "async def f() -> None:\n    yield 1",
        "async def f() -> None:\n    async def g() -> None:\n        pass",
        "async def f(a: int=1) -> int:\n    return a",
        "async def f(a) -> int:\n    return 1",
        "async def f():\n    pass",
        "async def f() -> int:\n    pass",
        "async def f(a: int) -> int:\n    return a\nprint(go(f(a=1)))",
        "async def f(a: int) -> int:\n    return a\nprint(go(f(True)))",
        "async def f(a: int) -> int:\n    return a\nprint(go(f(*[1])))",
        "async def f() -> None:\n    go(f())",
        "async def f() -> None:\n    pass\ndef g() -> None:\n    go(f())",
        "def f() -> None:\n    await pause(0)",
        "async def f() -> None:\n    pass\nasync def f() -> None:\n    pass",
        "async def f() -> None:\n    pass\ndef f() -> None:\n    pass",
    )]
    bad.append("async def f() -> None:\n    pass\n")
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
        for source in bad:
            inp.write_text(source)
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:" in conv.stderr,(source,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections")

if __name__=="__main__":
    main()
