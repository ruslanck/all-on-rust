"""Offline restricted sqlite3 INTEGER projection cross-check (CPython 3.12.16)."""
import argparse
import os
from pathlib import Path
import random
import shutil
import sqlite3
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MIN, MAX = -(1 << 63), (1 << 63) - 1
LOW, HIGH = MIN - 1, MAX + 1

HARNESS = r"""
#[test]
fn rejects_bad_rows() {
    assert!(py_sqlite3::Row::validate(vec![]).is_err());
    assert!(py_sqlite3::Row::validate(vec![0; 17]).is_err());
    for bad in [i128::MIN, i64::MIN as i128 - 1, i64::MAX as i128 + 1, i128::MAX] {
        assert!(py_sqlite3::Row::validate(vec![bad]).is_err());
        assert!(py_sqlite3::Row::validate(vec![0, bad]).is_err());
    }
    assert!(py_sqlite3::Row::validate(vec![i64::MIN as i128;16]).is_ok());
    assert!(py_sqlite3::Row::validate(vec![i64::MAX as i128;16]).is_ok());
}
"""


def fixtures():
    randomizer = random.Random(642026)
    probes = []
    for value in (MIN, MAX, -1, 0, 1, False, True):
        probes.append(("SELECT ?", [value]))
    probes.extend([
        ("select ? , ? ;   ", [7, -7]),
        ("\r\n\t SELECT\n?\t,\r?\r\n   \t;", [False, True]),
        (" " * 1016 + "SELECT ?", [42]),
        ("SELECT " + ", ".join(["?"] * 16), list(range(16))),
    ])
    spaces = ("", " ", "\t", "\r", "\n", " \r\n ")
    for _ in range(300):
        n = randomizer.randrange(1,17)
        select = "".join(c.upper() if randomizer.randrange(2) else c.lower() for c in "select")
        query = randomizer.choice(spaces) + select + randomizer.choice(spaces[1:]) + "?"
        for _ in range(n-1):
            query += randomizer.choice(spaces) + "," + randomizer.choice(spaces) + "?"
        query += randomizer.choice(spaces) + randomizer.choice(("", ";")) + randomizer.choice(spaces)
        values = [randomizer.choice((False, True, 0, MIN, MAX, randomizer.randint(MIN, MAX))) for _ in range(n)]
        probes.append((query, values))
    return probes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3,12,16):
        parser.error("reference requires CPython 3.12.16")
    rustc = shutil.which(args.rustc)
    if not rustc:
        parser.error("rustc not found")
    rustc = Path(rustc).resolve()
    probes = fixtures()
    with tempfile.TemporaryDirectory(prefix="aor-sqlite3-") as tmp:
        cwd = Path(tmp)
        src = cwd / "query.py"
        rs = cwd / "query.rs"
        lines = ["from sqlite3 import connect as C", "db=C(':memory:')"]
        expected = []
        with sqlite3.connect(':memory:') as connection:
            for i,(query, values) in enumerate(probes):
                params = tuple(values) if i % 2 else values
                row = connection.execute(query, params).fetchone()
                expected.append(f"{row} {len(row)} {bool(row)} {row[0]} {row[-1]}")
                lines.extend([f"row=db.execute({query!r}, {params!r}).fetchone()",
                              "print(row, len(row), bool(row), row[0], row[-1])"])
        src.write_text("\n".join(lines)+"\n", encoding="utf-8")
        sp.run([sys.executable, "-I", ROOT / "py2rust.py", src, "-o", rs], check=True)
        for opts in ([], ["-O"]):
            exe = cwd / ("query.exe" if os.name == "nt" else "query")
            sp.run([rustc, "--edition=2021", *opts, rs, "-o", exe], cwd=cwd, check=True)
            out = sp.check_output([exe], cwd=cwd, env={**os.environ,"PATH":""}, timeout=120)
            assert out.decode().splitlines() == expected
        with rs.open("a", encoding="utf-8") as file:
            file.write(HARNESS)
        for opts in ([], ["-O"]):
            sp.run([rustc, "--edition=2021", "--test", *opts, rs, "-o", exe], cwd=cwd, check=True)
            sp.run([exe, "--exact", "rejects_bad_rows"], cwd=cwd, env={**os.environ,"PATH":""}, check=True, timeout=120)
        connection = sqlite3.connect(':memory:')
        for val in (LOW, HIGH):
            try:
                connection.execute("SELECT ?", (val,)).fetchone()
            except OverflowError:
                pass
            else:
                raise AssertionError("CPython accepted out-of-range binding")
        connection.close()
    print(f"{len(probes)} exact projection cases, 10 native bound rejects, both debug and optimized.")


if __name__ == "__main__":
    main()
