"""Compare py2rust-generated native programs with CPython.

Run from the converter directory:

    python3 tests/smoke.py
    python3 tests/smoke.py --rustc /path/to/rustc
    python3 tests/smoke.py --extended --probes -- python3 py2rust.py

The command after '--', if supplied, is the converter to exercise. Only test
fixtures and generated output in a temporary directory are used. The native
executables are started from a separate empty directory with no Python on PATH.
"""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Case:
    name: str
    source: str


CORE = (
    Case("integer variables and precedence", """
        width = 7
        height = 5
        area = width * (height + 1)
        height = height + 2
        print(area, height, -(area - 5))
    """),
    Case("power and unary precedence", """
        n = 3
        print(2 ** n, (-2) ** 3, -2 ** 2, 0 ** 0)
    """),
    Case("Python signed floor division and remainder", """
        left = -7
        right = -3
        print(left // 3, left % 3)
        print(7 // right, 7 % right)
        print(left // right, left % right)
    """),
    Case("booleans and short circuit", """
        n = 4
        print(n >= 4, n != 4, not False)
        zero = 0
        print(False and (3 // zero > 0))
        print(True or (3 // zero > 0))
    """),
    Case("Unicode, escaping and concatenation", r'''
        label = "Привет {мир}"
        value = label + " — \"двойные кавычки\""
        print(value, "C:\\work\\file", "tab\tinside")
        print("new\nline")
    '''),
    Case("if, elif and else", """
        n = 5
        answer = "none"
        if n < 0:
            answer = "negative"
        elif n == 5:
            answer = "five"
        else:
            answer = "other"
        print(answer)
    """),
    Case("while, break, continue, pass", """
        i = 0
        total = 0
        while i < 10:
            i = i + 1
            if i == 2:
                continue
            if i == 6:
                break
            pass
            total = total + i
        print(total, i)
    """),
    Case("range with one, two and three arguments", """
        total = 0
        for i in range(4):
            total = total + i
        for j in range(2, 6):
            total = total + j
        for k in range(9, 0, -3):
            total = total + k
        for z in range(1, 0):
            total = -1
        print(total)
    """),
    Case("print with no arguments", """
        print("before")
        print()
        print("after")
    """),
)


EXTENDED = (
    Case("Python floating-point display", """
        real = 1.0
        print(real, 3 / 2, real + 2.0, -0.0)
    """),
    Case("stdlib math and explicit from-import", """
        import math
        from math import isqrt, ceil
        print(math.sqrt(16), isqrt(26), ceil(2.4))
    """),
    Case("typed function", """
        def weighted_sum(limit: int) -> int:
            total = 0
            for i in range(limit):
                total = total + 2 * i
            return total
        print(weighted_sum(6))
    """),
    Case("print literal sep and end", """
        print("one", "two", sep=" / ", end=";")
        print("done")
    """),
)


# Python features that may be outside the advertised subset. Clean translation
# rejection is OK. When the converter accepts one, the result must agree with
# CPython, or for numeric-domain overflow report a failure rather than wrap.
PROBES = (
    (Case("comparison chain", "x = 5\nprint(0 < x <= 5, 6 < x <= 9)\n"), False),
    (Case("loop variable remains bound", "for i in range(2):\n    pass\nprint(i)\n"), False),
    (Case("integer truthiness and short circuit", "print(2 and 3, 0 or 4)\n"), False),
    (Case("signed 128-bit bounds",
          "print(-170141183460469231731687303715884105728, "
          "170141183460469231731687303715884105727)\n"), False),
    (Case("overflow does not wrap",
          "x = 170141183460469231731687303715884105727\nprint(x + 1)\n"), True),
    (Case("power does not wrap", "x = 2\nprint(x ** 127)\n"), True),
    (Case("division overflow does not wrap",
          "x = -170141183460469231731687303715884105727 - 1\nprint(x // -1)\n"), True),
    (Case("negative exponent does not turn into unsigned",
          "exp = -2\nprint(2 ** exp)\n"), True),
    (Case("mixed numeric comparison near float precision limit",
          "x = 9007199254740993\nprint(x == 9007199254740992.0, x > 9007199254740992.0)\n"), False),
)


def executable(value):
    candidate = shutil.which(value)
    if candidate is None:
        raise ValueError(f"executable not found: {value}")
    return str(Path(candidate).absolute())


def resolve_command(command):
    if not command:
        return [sys.executable, str(ROOT / "py2rust.py")]
    resolved = [executable(command[0])]
    # Most invocations use 'python3 py2rust.py'; that path must still work
    # when the converter is launched from a temporary input directory.
    for arg in command[1:]:
        p = Path(arg)
        resolved.append(str(p.absolute()) if p.is_file() else arg)
    return resolved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc", help="Rust compiler path")
    parser.add_argument("--extended", action="store_true", help="require float/math/functions/print extras")
    parser.add_argument("--probes", action="store_true", help="check boundaries that may be unsupported")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if not __debug__:
        parser.error("run the test without Python's -O option")
    if options.timeout < 1:
        parser.error("--timeout must be positive")
    cmd = options.command[1:] if options.command[:1] == ["--"] else options.command
    try:
        converter = resolve_command(cmd)
        rustc = executable(options.rustc)
    except ValueError as exc:
        parser.error(str(exc))

    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    native_env = env.copy()
    native_env["PATH"] = ""
    n_exec = 0
    skipped = 0
    failures = []

    def run(args, cwd, run_env=env):
        return subprocess.run([str(x) for x in args], cwd=cwd, env=run_env,
                              capture_output=True, stdin=subprocess.DEVNULL,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=options.timeout)

    def output(result):
        return (f"exit={result.returncode}, stdout={result.stdout[-850:]!r}, "
                f"stderr={result.stderr[-1100:]!r}")

    def check(name, func):
        try:
            note = func()
        except (AssertionError, OSError, subprocess.TimeoutExpired) as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}")
        else:
            print(f"PASS {name}" + (f" ({note})" if note else ""))

    def rejects(result, path, lineno):
        assert result.returncode != 0, "accepted unsupported input"
        # A diagnostic should include the name and a one-based line and column.
        location = rf"{re.escape(path.name)}:{lineno}:[1-9][0-9]*(?![0-9])"
        assert re.search(location, result.stderr), f"missing {path.name}:{lineno}:column: {output(result)}"
        assert not result.stdout.strip(), f"partial source written to stdout: {output(result)}"

    def rejects_at_any_location(result, path):
        assert not result.stdout.strip(), f"partial source written to stdout: {output(result)}"
        location = rf"{re.escape(path.name)}:[1-9][0-9]*:[1-9][0-9]*(?![0-9])"
        assert re.search(location, result.stderr), f"missing unsupported syntax location: {output(result)}"

    with tempfile.TemporaryDirectory(prefix="py2rust-smoke-") as tmp:
        sandbox = Path(tmp)
        num = 0

        def fixture(source):
            nonlocal num
            num += 1
            case_dir = sandbox / f"case {num}"
            case_dir.mkdir()
            script = case_dir / "input file.py"
            script.write_text(textwrap.dedent(source).lstrip("\n"), encoding="utf-8")
            return case_dir, script

        def bridge(case, stdout_mode=False, may_reject=False, may_fail_native=False):
            nonlocal n_exec, skipped
            case_dir, script = fixture(case.source)
            expected = run([sys.executable, script], cwd=case_dir)
            assert expected.returncode == 0, f"invalid CPython reference fixture: {output(expected)}"
            rust_dir = case_dir / "native build"
            rust_dir.mkdir()
            rust_file = rust_dir / "translated.rs"
            args = [script] if stdout_mode else [script, "-o", rust_file]
            translated = run(converter + args, cwd=case_dir)
            if translated.returncode != 0 and may_reject:
                rejects_at_any_location(translated, script)
                assert not rust_file.exists(), "rejected input left a partial .rs file"
                skipped += 1
                return "rejected outside supported subset"
            assert translated.returncode == 0, f"translation failed: {output(translated)}"
            if stdout_mode:
                assert translated.stdout.strip(), "no Rust source on stdout"
                rust_file.write_text(translated.stdout, encoding="utf-8")
            else:
                assert rust_file.is_file() and rust_file.stat().st_size, "no Rust output file"
            # The compiler gets only this source; it cannot re-read the input.
            script.unlink()
            binary = rust_dir / ("program.exe" if os.name == "nt" else "program")
            built = run([rustc, "--edition=2021", "-O", rust_file, "-o", binary], cwd=rust_dir)
            assert built.returncode == 0, f"rustc failed: {output(built)}"
            n_exec += 1
            run_dir = case_dir / "empty working dir"
            run_dir.mkdir()
            actual = run([binary], cwd=run_dir, run_env=native_env)
            if may_fail_native and actual.returncode != 0:
                assert re.search(r"overflow|range|integer|exponent|power|переполн",
                                 actual.stderr, flags=re.IGNORECASE), output(actual)
                return "explicit numeric-domain failure, no silent wrap"
            assert actual.returncode == expected.returncode, output(actual)
            assert actual.stdout == expected.stdout, (
                f"wanted {expected.stdout!r}; got {actual.stdout!r}; error={actual.stderr!r}"
            )

        for index, case in enumerate(CORE + (EXTENDED if options.extended else ())):
            check(case.name, lambda c=case, i=index: bridge(c, stdout_mode=i == 0))
        if options.probes:
            for case, may_fail in PROBES:
                check(case.name, lambda c=case, m=may_fail: bridge(c, may_reject=True, may_fail_native=m))

        def unsupported(line, name, prefix="# first line\n# second line\n", lineno=3):
            case_dir, script = fixture(f"{prefix}{line}\n")
            rust_file = case_dir / "existing result.rs"
            # Reject in stdout mode too, not only when -o is supplied.
            rejects(run(converter + [script], cwd=case_dir), script, lineno)
            first = run(converter + [script, "-o", rust_file], cwd=case_dir)
            rejects(first, script, lineno)
            assert name in first.stderr, f"diagnostic omits '{name}': {output(first)}"
            assert not rust_file.exists(), "rejected input left a partial .rs file"
            sentinel = "/* A previous translation to preserve. */\n"
            rust_file.write_text(sentinel, encoding="utf-8")
            second = run(converter + [script, "-o", rust_file], cwd=case_dir)
            rejects(second, script, lineno)
            assert rust_file.read_text(encoding="utf-8") == sentinel, "rejection changed the existing .rs file"

        check("unsupported telebot import is atomic", lambda: unsupported("import telebot", "telebot"))
        check("unsupported matplotlib import is atomic",
              lambda: unsupported("from matplotlib import pyplot", "matplotlib"))
        check("late unsupported import emits no partial Rust",
              lambda: unsupported("import telebot", "", prefix='print("before failure")\n\n'))
        check("invalid Python reports the source location",
              lambda: unsupported("if True print(123)", ""))

        def preserve_input():
            case_dir, script = fixture('print("original")\n')
            original = script.read_bytes()
            result = run(converter + [script, "-o", script], cwd=case_dir)
            assert result.returncode != 0, "converter allowed input path as output"
            assert script.read_bytes() == original, "converter changed the original Python file"

        check("converter cannot overwrite its Python source", preserve_input)

    print(f"{n_exec} native executables run; {skipped} boundary cases rejected; {len(failures)} checks failed.")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
