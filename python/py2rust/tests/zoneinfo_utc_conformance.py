"""Offline UTC offset differential tests against Linux CPython 3.12.16."""
import argparse
from datetime import datetime, date, UTC
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HARNESS = """mod py_rt {
    pub type Pos = (usize, usize);
    pub fn fail(_pos: Pos, message: &str) -> ! { panic!("{message}"); }
}
mod adapter {
%RUNTIME%
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let parts = if line == "None" { None } else {
            let v: Vec<i32> = line.split(' ').map(|s| s.parse().unwrap()).collect();
            Some(v.try_into().unwrap())
        };
        let t = adapter::utcoffset(parts, (0, 0));
        writeln!(output, "{}\t{}\t{}\t{}\t{:.1}\t{}", t, t.days(),
                 t.seconds(), t.microseconds(), t.total_seconds(),
                 if t.truth() { "True" } else { "False" }).unwrap();
    }
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if (not __debug__ or sys.implementation.name != "cpython"
            or sys.version_info[:3] != (3, 12, 16) or not sys.platform.startswith("linux")):
        parser.error("use the pinned Linux reference CPython 3.12.16 without -O")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = opts.converter.resolve()
    rustc = Path(rustc).resolve()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    rng = random.Random(44)
    z = ZoneInfo("UTC")

    def tuple_for(ordinal):
        d = date.fromordinal(ordinal)
        return (d.year, d.month, d.day, rng.randrange(24), rng.randrange(60),
                rng.randrange(60), rng.randrange(1000000), rng.randrange(2))

    # Full Gregorian cycle plus both endpoints, leap/century boundaries,
    # randomized whole-range dates, and the special None argument.
    samples = [None]
    samples.extend(tuple_for(day) for day in range(date(1600, 1, 1).toordinal(),
                                                    date(2000, 1, 1).toordinal()))
    samples.extend(tuple_for(day) for day in (1, 2, date.max.toordinal() - 1, date.max.toordinal()))
    samples.extend(tuple_for(rng.randint(1, date.max.toordinal())) for _ in range(3000))
    samples.extend([(1, 1, 1, 0, 0, 0, 0, 0), (9999, 12, 31, 23, 59, 59, 999999, 1)])

    def expected(t):
        result = z.utcoffset(None if t is None else datetime(*t[:7], tzinfo=UTC, fold=t[7]))
        return f"{result}\t{result.days}\t{result.seconds}\t{result.microseconds}\t{result.total_seconds()}\t{bool(result)}\n"

    snapshot = ("\n".join("None" if t is None else " ".join(map(str, t)) for t in samples) + "\n").encode()
    expected_sweep = "".join(map(expected, samples)).encode()
    imports = ("import zoneinfo, datetime\nimport zoneinfo as Z\n"
               "from zoneinfo import ZoneInfo, ZoneInfo as F\n"
               "from datetime import datetime as D, timezone as T, UTC\n")
    selectors = ("ZoneInfo", "zoneinfo.ZoneInfo", "Z.ZoneInfo", "F")
    script = imports + ("a = F('UTC').utcoffset(None)\nb = F('UTC').utcoffset(D(2000,2,29))\n"
                        "print(a, str(b), bool(a), not a, a==b, a!=b, a<b, a<=b, a>b, a>=b)\n"
                        "print(a.days,a.seconds,a.microseconds,a.total_seconds(),f'{a}')\n"
                        "print(False and bool(F('UTC').utcoffset(D(0,1,1))))\n")
    for i, t in enumerate(rng.sample(samples[1:], 128) + samples[-2:]):
        zone = selectors[i % 4]
        tz = ("", ",tzinfo=None", ",tzinfo=T.utc", ",tzinfo=UTC")[i % 4]
        if i % 2:
            dt = "D(" + ",".join(map(str, t[:7])) + tz + f",fold={t[7]})"
        else:
            fields = ("year", "month", "day", "hour", "minute", "second", "microsecond")
            dt = "datetime.datetime(" + ",".join(f"{name}={value}" for name, value in zip(fields, t[:7])) + tz + f",fold={t[7]})"
        script += f"print({zone}('UTC').utcoffset({dt}))\n"

    invalid = ["D(0,1,1)", "D(-2147483648,1,1)", "D(10000,1,1)", "D(2024,0,1)",
               "D(2024,13,1)", "D(1900,2,29)", "D(2024,4,31)", "D(2024,1,0)",
               "D(1,1,1,-1)", "D(1,1,1,24)", "D(1,1,1,0,60)", "D(1,1,1,0,0,60)",
               "D(1,1,1,0,0,0,1000000)", "D(1,1,1,fold=-1)", "D(1,1,1,fold=2)",
               "D(0,13,32,25,61,61,1000001,fold=2)"]
    rejected = ["F('GMT').utcoffset(None)", "F('UTC').utcoffset(dt=None)",
                "F('UTC').utcoffset(3)", "F('UTC').utcoffset(D(1,1,True))",
                "F('UTC').utcoffset(D(1,1,1,fold=2**1))",
                "F('UTC').utcoffset(D(1,1,1,tzinfo=T))",
                "F('UT'+'C').utcoffset(None)", "F('UTC').utcoffset(D(2147483648,1,1))"]
    native = converter.with_name("native") / "zoneinfo_utc.rs"
    probe = HARNESS.replace("%RUNTIME%", native.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-zoneinfo-conf-") as temp:
        path = Path(temp)
        py, rs, exe = (path / x for x in ("case.py", "program.rs", "program"))

        def translate(source, *, rejects=False):
            py.write_text(source, encoding="utf-8")
            args = [sys.executable, "-I", str(converter), str(py), "-o", str(rs)]
            result = subprocess.run(args, cwd=path, env=env, capture_output=True,
                                    check=not rejects, timeout=60)
            py.unlink()
            return result

        def run(flags, *, data=None):
            subprocess.run([str(rustc), "--edition=2021", *flags, str(rs), "-o", str(exe)],
                           cwd=path, env=env, check=True, timeout=90)
            actual = subprocess.run([str(exe)], env=env | {"PATH": "", "TZ": "EST5EDT",
                                                           "PYTHONTZPATH": "/no-tzdata"},
                                    cwd=path, input=data, capture_output=True, timeout=30)
            exe.unlink()
            return actual

        for expression in rejected:
            source = imports + f"print({expression})\n"
            original = b"// sentinel: must not be overwritten\n"
            rs.write_bytes(original)
            rejection = translate(source, rejects=True)
            assert rejection.returncode != 0 and not rejection.stdout and rs.read_bytes() == original
            assert b"case.py:5:" in rejection.stderr, rejection
            rs.unlink()
            rejection = translate(source, rejects=True)
            assert rejection.returncode != 0 and not rejection.stdout and not rs.exists(), rejection

        oracle = subprocess.run([sys.executable, "-I", "-c", script], cwd=path, env=env,
                                capture_output=True, check=True, timeout=30)
        for tag, flags in (("debug", []), ("optimized", ["-O"])):
            translate(script)
            actual = run(flags)
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == oracle.stdout, actual
            for expression in invalid:
                source = imports + f"print(F('UTC').utcoffset({expression}))\n"
                ref = subprocess.run([sys.executable, "-I", "-c", source], cwd=path, env=env,
                                     capture_output=True, timeout=30)
                assert ref.returncode != 0 and not ref.stdout, ref
                translate(source)
                actual = run(flags)
                assert actual.returncode == 1 and not actual.stdout, actual
                wanted = b"runtime error: " + ref.stderr.splitlines()[-1] + b"\n"
                assert b"case.py:5:" in actual.stderr and actual.stderr.endswith(wanted), (wanted, actual)
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags, data=snapshot)
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == expected_sweep, (
                actual.returncode, actual.stderr[:300], len(actual.stdout))
            print(f"{tag}: {len(oracle.stdout.splitlines())} CLI lines, {len(invalid)} runtime errors, "
                  f"{len(samples)} native samples match CPython 3.12.16; {len(rejected)} atomic rejects")


if __name__ == "__main__":
    main()
