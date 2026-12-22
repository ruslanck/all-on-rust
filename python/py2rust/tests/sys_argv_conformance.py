"""Explicit argv[0] contract; CPython 3.12.16 on Linux x86_64.
All arguments and execution environments are synthetic. No real process argv
or environment is inspected by the fixture.
"""
from pathlib import Path
import random
import shutil
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "py2rust.py"
ENV = {"PATH": "", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
TOOL_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1"}
MISSING = b"sys.argv requires the original script argv[0] as the first runtime argument"
UNICODE = b"sys.argv requires Unicode scalar arguments"
LIMIT = b"sys.argv supports at most 4096 arguments and 1048576 UTF-8 bytes"


def run(argv, cwd, env=ENV, **kw):
    return sp.run(argv, cwd=cwd, env=env, stdout=sp.PIPE, stderr=sp.PIPE,
                  timeout=90, **kw)


def good(argv, cwd, env=ENV, **kw):
    p = run(argv, cwd, env, **kw)
    assert p.returncode == 0, (p.returncode, p.stderr[-2000:])
    return p.stdout


def build(root, text, rustc, flags):
    src, rust, binpath = root / "synthetic input.py", root / "test.rs", root / "test"
    src.write_text(text, encoding="utf-8")
    good([sys.executable, CONVERTER, src, "-o", rust], root, TOOL_ENV)
    good([rustc, "--edition=2021", *flags, rust, "-o", binpath], root, TOOL_ENV)
    return src, binpath


def compare(src, binary, root, words):
    # CPython sees the relative script name, not the native executable path.
    ref = good([sys.executable, "-X", "utf8", src.name, *words], root)
    actual = good([binary, src.name, *words], root)
    assert actual == ref, (actual[:200], ref[:200])
    return len(ref.splitlines())


def diagnostic(binary, root, words, expected):
    p = run([binary, *words], root)
    assert p.returncode == 1 and expected in p.stderr, (p.returncode, p.stderr[-2000:])
    assert b"runtime error:" in p.stderr


def exercise(root, rustc, flags):
    source = """import sys as S
from sys import argv as A
def get(i: int) -> str:
    return A[i]
x = y = S.argv
print(x, len(y), bool(x), str(A), x == A == y, x != y)
print(get(0), y[-1], S.argv[len(x)-1], f"{A}")
for name in S.argv:
    print(name)
for name in x:
    print(name)
for name in A:
    print(name)
"""
    src, exe = build(root, source, rustc, flags)
    lines = 0
    rng = random.Random(54)
    charsets = [0x20, 0x7f, 0xa0, 0x300, 0x500, 0xe000, 0x1f600, 0x10ffff]
    cases = [[], [""], ["a b", "line\nnext", "tab\t", "cr\r", "'\"\\", "тест 😀"],
             [chr(v) for v in charsets], ["-x", "--", "-m", "$HOME", ";no execution", "a=b"]]
    for _ in range(90):
        words = []
        for _ in range(rng.randrange(16)):
            chars = []
            for _ in range(rng.randrange(12)):
                c = rng.choice(charsets) if rng.random() < 0.3 else rng.randrange(1, 0x110000)
                if 0xd800 <= c <= 0xdfff:
                    c = 0x10000
                chars.append(chr(c))
            words.append("".join(chars))
        cases.append(words)
    for words in cases:
        lines += compare(src, exe, root, words)
    diagnostic(exe, root, [], MISSING)
    diagnostic(exe, root, [""], MISSING)
    diagnostic(exe, root, [src.name, b"\xff"], UNICODE)
    diagnostic(exe, root, [src.name, *([""] * 4096)], LIMIT)
    diagnostic(exe, root, [src.name, *(["a" * 100000] * 11)], LIMIT)

    src, exe = build(root, "import sys\nprint(len(sys.argv), len(sys.argv[-1]))\n", rustc, flags)
    lines += compare(src, exe, root, [""] * 4095)
    size = 1_048_576 - len(src.name.encode())
    words = ["a" * 100000] * (size // 100000) + ["a" * (size % 100000)]
    lines += compare(src, exe, root, words)
    words[-1] += "a"
    diagnostic(exe, root, [src.name, *words], LIMIT)

    for idx, token in [
        ("1", b"IndexError: list index out of range"),
        ("-2", b"IndexError: list index out of range"),
        ("9223372036854775808", b"IndexError: cannot fit 'int' into an index-sized integer"),
        ("-9223372036854775809", b"IndexError: cannot fit 'int' into an index-sized integer"),
    ]:
        src, exe = build(root, f"from sys import argv as a\nprint(a[{idx}])\n", rustc, flags)
        py = run([sys.executable, "-X", "utf8", src.name], root)
        assert py.returncode == 1 and token in py.stderr
        diagnostic(exe, root, [src.name], token)
    _, exe = build(root, "import sys\nprint(7 if True else len(sys.argv))\n", rustc, flags)
    assert good([exe], root) == b"7\n"
    print(f"PASS {flags or ['debug']}: {lines} translated CLI lines, 95+ argv cases, exact diagnostics/guards")


def reject(root):
    source = root / "reject.py"; rust = root / "keep.rs"
    forms = [
        "S.argv()", "A()", "A[1:]", "S.argv[1:2]", "A[True]", "A[1.2]",
        "S.argv=['x']", "A=[]", "S.argv[0]='x'", "S.argv.append('x')",
        "x=A\nx.append('a')", "A.pop()", "A.clear()", "A[0]+='x'", "del A[0]",
        "A == []", "A < S.argv", "A is S.argv", "A + A", "S.path",
        "S.exit(0)", "from sys import path", "from sys import *",
        "from sys import argv as print", "import sys as __annotations__",
        "__builtins__=A", "__annotations__=A",
    ]
    for bad in forms:
        source.write_text("import sys as S\nfrom sys import argv as A\n" + bad + "\n", encoding="utf-8")
        rust.write_text("keep", encoding="utf-8")
        for opt in ([], ["-o", rust]):
            p = run([sys.executable, CONVERTER, source, *opt], root, TOOL_ENV)
            assert p.returncode and not p.stdout and rust.read_text() == "keep", bad
        other = root / "not-created.rs"
        p = run([sys.executable, CONVERTER, source, "-o", other], root, TOOL_ENV)
        assert p.returncode and not other.exists(), bad
    print(f"PASS {len(forms)} atomic rejection fixtures in three output modes")


def main():
    if not sys.platform.startswith("linux") or sys.maxsize != (1 << 63)-1:
        print("SKIP: Linux x86_64 UTF-8 argv verification only")
        return
    rustc = shutil.which("rustc")
    assert rustc, "rustc not found"
    with tempfile.TemporaryDirectory(prefix="aor-sys-") as tmp:
        root = Path(tmp)
        for flags in ([], ["-O"]):
            exercise(root, Path(rustc).absolute(), flags)
        reject(root)


if __name__ == "__main__":
    main()
