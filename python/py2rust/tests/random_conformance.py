#!/usr/bin/env python3
"""Offline first-result CPython 3.12.16 integer-seed MT19937 differential."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import random as R\nfrom random import Random as New\n"
MAX = (1 << 127) - 1


def run(args, cwd, native=False, extra=None):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    if native:
        env["PATH"] = ""
    if extra:
        env.update(extra)
    return sp.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)


def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace")[-4000:])


def main():
    assert sys.version_info[:3] == (3, 12, 16)
    # All reference seeds are generated deterministically for synthetic tests.
    # In particular check both sides of each 32-bit word boundary, gaps of
    # zero words, high bits, and shared low bits.
    seeds = {0, 1, 2, 42, MAX}
    for bit in range(127):
        seeds.update(i for i in ((1 << bit)-1, 1 << bit, (1 << bit)+1) if i <= MAX)
    for bit in (32, 64, 96, 126):
        seeds.update(((1 << bit) + 1, (1 << bit) + (1 << 31), (1 << bit) + ((1 << 32)-1)))
    sample = random.Random(20261224)
    seeds.update(sample.getrandbits(127) for _ in range(1024))
    seed_vector = sorted(seeds)
    expected = [int(random.Random(seed).random() * (1 << 53)) for seed in seed_vector]
    vectors = "from itertools import islice\nimport random\nfrom random import Random\n"
    vectors += f"seeds = {seed_vector!r}\n"
    vectors += f"for seed in islice(seeds, {len(seed_vector)}):\n"
    vectors += "    r: float = Random(seed).random()\n    print(int(r*9007199254740992.0), r == R.Random(seed).random(), 0.0 <= r < 1.0)\n"
    fixtures = [vectors, """
def once(value: int) -> int:
    print(value)
    return value

def output(value: int) -> float:
    return R.Random(value).random()
x: float = New(once(42)).random()
print(x, x == 0.6394267984578837, output(42) == x)
print(False and bool(New(-1).random()), True or bool(New(-2).random()))
New(3).random()
print(New(3).random() == New(3).random())
""", """
for i in range(4096):
    seed: int = i*1298074214633706907132624082305024 + 123456789
    print(int(New(seed).random()*9007199254740992.0))
""", """
from locale import localeconv
from math import floor
from platform import system
from asyncio import sleep, run
async def sample(n: int) -> float:
    await sleep(0)
    return New(n).random()
print(system(), localeconv()['decimal_point'], floor(run(sample(99))*9007199254740992.0))
"""]
    bad = ["New()", "New(1)", "rng=New(1)", "New(1).random", "x=New",
           "R.Random", "R.Random().random()", "New(None).random()", "New(True).random()",
           "New(False).random()", "New(42.0).random()", "New('42').random()",
           "New(b'42').random()", "New([1]).random()", "New(1j).random()", "New(1,2).random()",
           "New(seed=1).random()", "New(x=1).random()", "New(*[1]).random()",
           "New(**{'seed':1}).random()", "New(1).random(1)", "New(1).random(*[])",
           "New(1).random(**{})", "New(1).random(x=1)", "New(1).seed(2)",
           "New(1).getstate()", "New(1).getrandbits(3)", "R.random()", "R.seed(1)",
           "R.SystemRandom().random()", "from random import random", "from random import randint",
           "from random import SystemRandom", "from random import *", "New=1", "R=1",
           "from random import Random as print", "def f(New:int)->int: return New",
           f"New({MAX+1}).random()", "del New", "New(1).random().random()"]
    runtime_bad = ["print(New(-1).random())", "s:int=-4\nprint(New(s).random())",
                   "def neg(n:int)->int: return -n\nprint(New(neg(1)).random())",
                   f"print(New(-{MAX}-1).random())"]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d); inp = path/"case.py"; output = path/"case.rs"
        binary = path/("binary.exe" if os.name == "nt" else "binary")
        isolate = path/"isolated"; isolate.mkdir()
        total = 0
        for index, code in enumerate(fixtures):
            inp.write_text(PREFIX+code)
            py = run([sys.executable,"-I",str(inp)],path); checked(py)
            assert not py.stderr
            if index == 0:
                observed = [int(line.split()[0]) for line in py.stdout.splitlines()]
                assert observed == expected and all(line.endswith(b"True True") for line in py.stdout.splitlines())
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            rust = output.read_bytes()
            assert b"mod py_random {" in rust and b"wrapping_mul" in rust
            assert b"Copyright (C) 1997 - 2002, Makoto Matsumoto and Takuji Nishimura" in rust
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                for env in ({}, {"PYTHONHASHSEED":"17", "LANG":"not_a_locale","LC_ALL":"C"}):
                    actual = run([str(binary)],isolate,True,env); checked(actual)
                    assert actual.stdout == py.stdout, (index, actual.stdout[:400], py.stdout[:400])
                    assert not actual.stderr
            total += len(py.stdout)
        for statement in bad:
            inp.write_text(PREFIX+statement+"\n")
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:3:" in conv.stderr,(statement,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        for statement in runtime_bad:
            inp.write_text(PREFIX+statement+"\n")
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True)
                expected_line=3+statement.count("\n")
                assert actual.returncode==1 and not actual.stdout and f"case.py:{expected_line}:".encode() in actual.stderr
                assert b"ValueError: random.Random seed outside supported nonnegative signed i128 range" in actual.stderr
        for source in ("print(7)\n", "import random\nprint(7)\n", "from random import Random as New\nprint(7)\n"):
            inp.write_text(source)
            result=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)],path);checked(result)
            assert b"mod py_random {" not in result.stdout
        print(f"{len(fixtures)} actual CLI fixtures, {len(seed_vector)+4096} seed vectors, {total} stdout bytes each debug/-O under two environment sets, {len(bad)*3} atomic rejections, {len(runtime_bad)*2} negative-seed failures, 3 unused-module checks")


if __name__ == "__main__":
    main()
