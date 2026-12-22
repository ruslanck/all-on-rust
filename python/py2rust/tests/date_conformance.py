"""Differential checks for date.fromisoformat('YYYY-MM-DD').isoformat() in standalone Rust."""

import argparse
from datetime import date
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FORMS = (
    ("import datetime", "datetime.date"),
    ("import datetime as dt", "dt.date"),
    ("from datetime import date", "date"),
    ("from datetime import date as D", "D"),
)
EDGE_YEARS = (0, 1, 4, 99, 100, 399, 400, 999, 1000, 1582, 1899, 1900, 1901,
              1999, 2000, 2004, 2099, 2100, 2101, 2399, 2400, 2401, 9999)
INVALID = (
    "0000-01-01", "0000-00-00", "0000-99-99", "0001-02-29", "0004-02-30", "0100-02-29",
    "0400-02-00", "1900-02-29", "1999-02-29", "2000-02-30", "2000-00-99", "2000-13-00",
    "2000-99-01", "2024-01-00", "2024-04-31", "2024-06-31", "2024-09-31", "2024-11-31",
    "2024-12-32", "2100-02-29", "9999-12-99",
)


def reference(value):
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        return f"ValueError: {exc}"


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
    rng = random.Random(41)
    dates = [date(y, m, d).isoformat() for y in EDGE_YEARS if y for m, d in
             ((1, 1), (2, 28), (3, 1), (4, 30), (8, 31), (11, 30), (12, 31))]
    dates += [date.fromordinal(rng.randrange(1, date.max.toordinal() + 1)).isoformat() for _ in range(160)]
    dates += ["0004-02-29", "0400-02-29", "2000-02-29", "2400-02-29"]
    lines = [decl for decl, _ in FORMS]
    for i, dt in enumerate(dates):
        _, cls = FORMS[i % len(FORMS)]
        lines.append(f"print({cls}.fromisoformat({dt!r}).isoformat())")
    lines += ["if False:", "    print(date.fromisoformat('0000-00-00').isoformat())"]
    expected = ("\n".join(map(reference, dates)) + "\n").encode()
    runtime = opts.converter.resolve().with_name("native") / "date.rs"
    rust_probe = """mod py_rt {
    pub type Pos = (usize, usize);
    pub fn fail(_pos: Pos, message: &str) -> ! { panic!("{message}"); }
}
mod date_adapter {
""" + runtime.read_text(encoding="utf-8") + """
    pub fn probe(value: &str) -> String {
        match date_parts(value) {
            Ok(_) => parse_iso_date(value, (0, 0)),
            Err(msg) => msg.to_owned(),
        }
    }
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        writeln!(out, "{}", date_adapter::probe(&line)).unwrap();
    }
}
"""
    edge_years = sorted(set(range(2000, 2400)).union(EDGE_YEARS))
    cycle = [f"{y:04}-{m:02}-{d:02}" for y in edge_years for m in range(14) for d in range(33)]
    with tempfile.TemporaryDirectory(prefix="aor-date-conf-") as temp:
        path = Path(temp)
        py = path / "case.py"
        rs = path / "program.rs"
        exe = path / ("program.exe" if os.name == "nt" else "program")

        def translate(src):
            py.write_text(src + "\n", encoding="utf-8")
            subprocess.run([sys.executable, "-I", str(converter), str(py), "-o", str(rs)],
                           cwd=path, env=env, check=True, timeout=60)
            py.unlink()

        def run(flags, *, data=None):
            subprocess.run([str(rustc), "--edition=2021", *flags, str(rs), "-o", str(exe)],
                           cwd=path, env=env, check=True, timeout=90)
            actual = subprocess.run([str(exe)], env=env | {"PATH": ""}, cwd=path,
                                    input=data, capture_output=True, timeout=25)
            exe.unlink()
            return actual

        for mode, flags in (("debug", []), ("optimized", ["-O"])):
            translate("\n".join(lines))
            actual = run(flags)
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == expected, actual
            for i, dt in enumerate(INVALID):
                decl, cls = FORMS[i % len(FORMS)]
                translate(f"{decl}\nprint({cls}.fromisoformat({dt!r}).isoformat())")
                actual = run(flags)
                assert actual.returncode == 1 and not actual.stdout, actual
                wanted = f"case.py:2:7: runtime error: {reference(dt)}\n".encode()
                assert actual.stderr.endswith(wanted), (wanted, actual)
            rs.write_text(rust_probe, encoding="utf-8")
            actual = run(flags, data=("\n".join(cycle) + "\n").encode())
            assert actual.returncode == 0 and not actual.stderr, actual.stderr
            for target, output in zip(cycle, actual.stdout.decode().splitlines(), strict=True):
                assert reference(target) == output, (target, reference(target), output)
            print(f"{mode}: {len(dates)} results, {len(INVALID)} runtime errors and "
                  f"{len(cycle)} native cycle cases match CPython 3.12.16")


if __name__ == "__main__":
    main()
