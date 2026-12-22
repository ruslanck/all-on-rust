"""Compare the inline UTC email date subset to pinned CPython 3.12.16."""

import argparse
from calendar import monthrange
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
HEADER = "from datetime import datetime as Date, UTC\nfrom email.utils import format_datetime as fmt\n"


def valid_dates():
    # One date for every year of a full Gregorian cycle, with month coverage.
    for year in range(1600, 2000):
        month = year % 12 + 1
        yield year, month, monthrange(year, month)[1], year % 24, year % 60, (year + 1) % 60, 999999
    for year in (1, 4, 99, 100, 399, 400, 999, 1000, 1582, 1900, 1970, 2000, 2100, 2400, 9999):
        for month in range(1, 13):
            yield year, month, 1, 0, 0, 0, 0
            yield year, month, monthrange(year, month)[1], 23, 59, 59, 999999
    rng = random.Random(38)
    for _ in range(256):
        year, month = rng.randrange(1, 10000), rng.randrange(1, 13)
        yield year, month, rng.randrange(1, monthrange(year, month)[1] + 1), rng.randrange(24), \
            rng.randrange(60), rng.randrange(60), rng.randrange(1_000_000)


def invalid_dates():
    defaults = [2024, 2, 1, 0, 0, 0, 0]
    limits = [
        (-2147483648, -1, 0, 10000, 2147483647),
        (-1, 0, 13), (-1, 0, 30, 31, 32), (-1, 24),
        (-1, 60), (-1, 60), (-1, 1_000_000),
    ]
    for index, values in enumerate(limits):
        for value in values:
            parts = defaults.copy()
            parts[index] = value
            yield tuple(parts)
    for stamp in ((100, 2, 29), (1900, 2, 29), (2100, 2, 29), (2026, 11, 31)):
        yield stamp


def constructor(parts):
    return "Date(" + ", ".join(map(str, parts)) + ", tzinfo=UTC)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if sys.version_info[:3] != (3, 12, 16):
        parser.error("use the pinned reference CPython 3.12.16")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    rustc, converter = Path(rustc).resolve(), opts.converter.resolve()
    base_env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "PYTHONOPTIMIZE"):
        base_env.pop(name, None)
    base_env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", LC_ALL="C", TZ="UTC+11")
    oracle = "import runpy,sys;sys.stdout.reconfigure(newline='\\n');runpy.run_path(sys.argv[1],run_name='__main__')"
    dates, invalid = list(valid_dates()), list(invalid_dates())
    with tempfile.TemporaryDirectory(prefix="aor-email-datetime-") as tmp:
        work = Path(tmp)
        src, rust = work / "fixture.py", work / "fixture.rs"
        exe = work / ("fixture.exe" if os.name == "nt" else "fixture")
        runtime = work / "empty runtime"
        runtime.mkdir()

        def run(*args, native=False):
            env = base_env | {"PATH": "", "TZ": "UTC-9"} if native else base_env
            return subprocess.run([str(x) for x in args], cwd=runtime if native else work,
                                  env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=100)

        def prepare(program):
            src.write_text(program, encoding="utf-8")
            ref = run(sys.executable, "-I", "-c", oracle, src)
            translated = run(sys.executable, "-I", converter, src, "-o", rust)
            assert translated.returncode == 0, translated.stderr
            assert b"mod py_email {" in rust.read_bytes()
            src.unlink()
            return ref

        def build_run(flags):
            compiled = run(rustc, "--edition=2021", *flags, rust, "-o", exe)
            assert compiled.returncode == 0, compiled.stderr
            return run(exe, native=True)

        for label, flags in (("debug", ()), ("-O", ("-O",))):
            # Keep each generated Rust program small without reducing coverage.
            for start in range(0, len(dates), 128):
                group = dates[start:start + 128]
                program = HEADER + "".join(
                    f"print(fmt({constructor(parts)}), fmt(usegmt=True, dt={constructor(parts)}), sep='|')\n"
                    for parts in group
                )
                expected = prepare(program)
                assert expected.returncode == 0 and not expected.stderr, expected.stderr
                actual = build_run(flags)
                assert (actual.returncode, actual.stdout, actual.stderr) == (0, expected.stdout, b""), (
                    label, start, actual.stderr
                )
            for parts in invalid:
                # Preserve the already-printed line and reject at the constructor.
                expected = prepare(HEADER + f"print('before')\nprint(fmt({constructor(parts)}))\nprint('after')\n")
                assert expected.returncode == 1 and expected.stdout == b"before\n", expected.stderr
                message = expected.stderr.splitlines()[-1]
                assert message.startswith(b"ValueError: "), expected.stderr
                actual = build_run(flags)
                assert actual.returncode == 1 and actual.stdout == expected.stdout, (parts, actual.stderr)
                assert actual.stderr.splitlines() == [b"fixture.py:4:11: runtime error: " + message], (
                    parts, actual.stderr, message
                )
            print(f"{label}: {len(dates) * 2} UTC results and {len(invalid)} errors match CPython 3.12.16")


if __name__ == "__main__":
    main()
