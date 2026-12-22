"""Differential checks for limited calendar.isleap and monthrange without a Python runtime."""
import argparse
import calendar
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MIN = -(1 << 127)
MAX = (1 << 127) - 1
EDGE = (MIN, MIN + 1, MIN + 399, -10000, -9999, -2000, -1900,
        -400, -399, -100, -4, -1, 0, 1, 4, 99, 100, 399, 400,
        1582, 1899, 1900, 1901, 1999, 2000, 2004, 2099, 2100,
        2399, 2400, 9999, 10000, MAX - 400, MAX - 1, MAX)
NATIVE_HARNESS = """mod py_rt {
    pub type Pos = (usize, usize);
    pub fn fail(_pos: Pos, message: &str) -> ! { panic!("{message}"); }
}
mod adapter {
%RUNTIME%
    pub fn check(y: i128, m: i128) -> String {
        match month_parts(y, m) {
            Some(parts) => {
                let public = monthrange(y, m, (0, 0));
                assert_eq!((parts.0, parts.1), (public.0, public.1));
                format!("{}\\t{}\\t{}\\t{}", i32::from(isleap(y)), parts.0, parts.1, parts)
            },
            None => format!("{}\\tinvalid", i32::from(isleap(y))),
        }
    }
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let (y, m) = line.split_once(' ').unwrap();
        writeln!(output, "{}", adapter::check(y.parse().unwrap(), m.parse().unwrap())).unwrap();
    }
}
"""


def expected_native(y, m):
    leap = int(calendar.isleap(y))
    try:
        actual = calendar.monthrange(y, m)
    except calendar.IllegalMonthError:
        return f"{leap}\tinvalid"
    return f"{leap}\t{int(actual[0])}\t{actual[1]}\t{actual}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if not __debug__ or sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 16):
        parser.error("use the pinned reference CPython 3.12.16 without -O")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = opts.converter.resolve()
    rustc = Path(rustc).resolve()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    rng = random.Random(42)
    test_years = sorted(set(range(-400, 400)) | set(range(1800, 2200)) | set(EDGE))
    test_years += [rng.randrange(MIN, MAX + 1) for _ in range(1200)]
    cases = [(y, m) for y in test_years for m in (-1, 0, *range(1, 13), 13, MAX, MIN)]
    snapshot = ("\n".join(f"{y} {m}" for y, m in cases) + "\n").encode()
    expected_sweep = ("\n".join(expected_native(y, m) for y, m in cases) + "\n").encode()
    script = [
        "import calendar",
        "import calendar as C",
        "from calendar import isleap, monthrange as mr",
        "from calendar import monthrange, isleap as L",
        "from datetime import date",
        "def year() -> int:",
        '    print("first")',
        "    return -100",
        "def month() -> int:",
        '    print("second")',
        "    return 2",
        "print(date.fromisoformat('2000-02-29').isoformat())",
        "p = mr(year(), month())",
        "w, n = p",
        "print(p, str(p), p[0], p[-2], p[1], p[-1], int(w), float(w), str(w), bool(w), n, len(p), bool(p))",
        "print(p == C.monthrange(300, 2), 3 < w, w <= 5, p > mr(0, 10))",
    ]
    selectors = (("calendar.isleap", "C.monthrange"), ("L", "mr"), ("isleap", "monthrange"))
    for i, y in enumerate((*EDGE, *(rng.choice(test_years) for _ in range(108)))):
        a, b = selectors[i % len(selectors)]
        month = i % 12 + 1
        script.append(f"print({a}({y}), {b}({y}, {month}), {b}({y}, {month})[0], {b}({y}, {month})[-1])")
    invalid = [
        *((f"C.monthrange({year}, {m})", year, m, None)
          for year, m in ((0, 0), (2000, -1), (-1984, 13), (MIN, MIN), (MAX, MAX))),
        *((f"C.monthrange(2026, 12)[{i}]", 2026, 12, i) for i in (-3, 2, MIN, MAX)),
    ]
    runtime = converter.with_name("native") / "calendar.rs"
    probe = NATIVE_HARNESS.replace("%RUNTIME%", runtime.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-calendar-conf-") as temp:
        path = Path(temp)
        py, rs = path / "case.py", path / "program.rs"
        exe = path / ("program.exe" if os.name == "nt" else "program")

        def translate(source):
            py.write_text(source + "\n", encoding="utf-8")
            subprocess.run([sys.executable, "-I", str(converter), str(py), "-o", str(rs)],
                           cwd=path, env=env, check=True, timeout=60)
            py.unlink()

        def run(flags, *, data=None):
            subprocess.run([str(rustc), "--edition=2021", *flags, str(rs), "-o", str(exe)],
                           cwd=path, env=env, check=True, timeout=90)
            actual = subprocess.run([str(exe)], env=env | {"PATH": ""}, cwd=path,
                                    input=data, capture_output=True, timeout=30)
            exe.unlink()
            return actual

        reference = subprocess.run([sys.executable, "-I", "-c", "\n".join(script)],
                                   cwd=path, env=env, capture_output=True, check=True, timeout=30)
        for tag, flags in (("debug", []), ("optimized", ["-O"])):
            translate("\n".join(script))
            actual = run(flags)
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == reference.stdout, actual
            for expression, y, m, index in invalid:
                try:
                    pair = calendar.monthrange(y, m)
                    assert index is not None
                    pair[index]
                except (calendar.IllegalMonthError, IndexError) as exc:
                    cls = type(exc)
                    qualifier = "" if cls.__module__ == "builtins" else f"{cls.__module__}."
                    error = f"{qualifier}{cls.__name__}: {exc}"
                else:
                    raise AssertionError(expression)
                translate("import calendar as C\nprint(" + expression + ")")
                actual = run(flags)
                assert actual.returncode == 1 and not actual.stdout, actual
                wanted = f"case.py:2:7: runtime error: {error}\n".encode()
                assert actual.stderr.endswith(wanted), (wanted, actual)
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags, data=snapshot)
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == expected_sweep, (
                actual.returncode, actual.stderr[:300],
                next(((case, e, r) for case, e, r in zip(cases, expected_sweep.splitlines(),
                                                        actual.stdout.splitlines()) if e != r), None))
            print(f"{tag}: {len(reference.stdout.splitlines())} CLI lines, {len(invalid)} runtime errors "
                  f"and {len(cases)} native cases match CPython 3.12.16")


if __name__ == "__main__":
    main()
