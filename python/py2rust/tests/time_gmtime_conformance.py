"""Offline POSIX/UTC differential tests against CPython 3.12.16 on Linux."""
import argparse
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
MIN, MAX = -62_135_596_800, 253_402_300_799
DAY = 86_400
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
        let t = adapter::gmtime(line.unwrap().parse().unwrap());
        for i in 0..t.len() {
            assert_eq!(t.field(i as usize), t.at(i - t.len(), (0, 0)));
        }
        writeln!(output, "{}\t{}\t{}\t{}", t, t.zone(), t.gmtoff(), t.len()).unwrap();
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
    rng = random.Random(43)
    centers = (MIN, MIN + DAY, -62_104_060_800, -56_400_000_000, -11_644_473_600,
               -2_208_988_800, -(1 << 31), -DAY, 0, DAY, 951_782_400, 978_307_200,
               1 << 31, 4_107_542_400, 13_574_563_200, MAX - DAY, MAX)
    boundaries = sorted({c + shift for c in centers for shift in (-3601, -60, -1, 0, 1, 60, 3601)
                         if MIN <= c + shift <= MAX})
    sample_count = 9000
    sweep = sorted(set(boundaries) | {rng.randint(MIN, MAX) for _ in range(sample_count)}
                   | set(range(-2_208_988_800, 7_258_118_400, DAY)))
    snapshot = ("\n".join(map(str, sweep)) + "\n").encode()

    def expected(t):
        result = time.gmtime(t)
        return f"{result}\t{result.tm_zone}\t{result.tm_gmtoff}\t{len(result)}\n"

    expected_sweep = "".join(map(expected, sweep)).encode()
    selectors = ("time.gmtime", "T.gmtime", "gmtime", "utc")
    cases = boundaries + rng.sample(sweep, 112)
    script = (
        "import time\nimport time as T\nfrom time import gmtime, gmtime as utc\n"
        "def offset() -> int:\n"
        '    print("index evaluated")\n'
        "    return -9\n"
        "z = utc(0)\nx = utc(-1)\n"
        "print(z, str(z), z[offset()], len(x), bool(x), x < z, z == gmtime(+0), z != x)\n"
        "print(x.tm_year, x.tm_mon, x.tm_mday, x.tm_hour, x.tm_min, x.tm_sec, "
        "x.tm_wday, x.tm_yday, x.tm_isdst, x.tm_gmtoff, x.tm_zone)\n"
        'print(f"{z}", x[-1], z[0], utc(-0x10).tm_sec)\n'
        + "\n".join(f"print({selectors[i % 4]}({t}))" for i, t in enumerate(cases)) + "\n"
    )
    native = converter.with_name("native") / "time_gmtime.rs"
    probe = HARNESS.replace("%RUNTIME%", native.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-gmtime-conf-") as temp:
        path = Path(temp)
        py, rs, exe = (path / x for x in ("case.py", "program.rs", "program"))

        def translate(source, *, rejects=False):
            py.write_text(source, encoding="utf-8")
            args = [sys.executable, "-I", str(converter), str(py), "-o", str(rs)]
            result = subprocess.run(args, cwd=path, env=env, capture_output=True,
                                    check=not rejects, timeout=60)
            py.unlink()
            return result

        def run(flags, *, data=None, tz="UTC0"):
            subprocess.run([str(rustc), "--edition=2021", *flags, str(rs), "-o", str(exe)],
                           cwd=path, env=env, check=True, timeout=90)
            actual = subprocess.run([str(exe)], env=env | {"PATH": "", "TZ": tz}, cwd=path,
                                    input=data, capture_output=True, timeout=30)
            exe.unlink()
            return actual

        for literal in (MIN - 1, MAX + 1, -(1 << 127), 1 << 127):
            reject = translate(f"from time import gmtime\nprint(gmtime({literal}))\n", rejects=True)
            assert reject.returncode != 0 and not reject.stdout and not rs.exists(), reject
            assert b"case.py:2:14:" in reject.stderr and b"UTC years 0001-9999" in reject.stderr, reject
        ref = subprocess.run([sys.executable, "-I", "-c", script],
                             cwd=path, env=env | {"TZ": "UTC0"},
                             capture_output=True, check=True, timeout=30)
        for tag, flags in (("debug", []), ("optimized", ["-O"])):
            translate(script)
            actual = run(flags, tz="EST5EDT")
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == ref.stdout, actual
            for index in (-10, 9, -(1 << 127), (1 << 127) - 1):
                bad = f"import time\nprint(time.gmtime(0)[{index}])\n"
                oracle = subprocess.run([sys.executable, "-I", "-c", bad],
                                        cwd=path, env=env, capture_output=True, timeout=30)
                assert oracle.returncode != 0 and not oracle.stdout, oracle
                translate(bad)
                actual = run(flags)
                assert actual.returncode == 1 and not actual.stdout, actual
                wanted = b"case.py:2:7: runtime error: " + oracle.stderr.splitlines()[-1] + b"\n"
                assert actual.stderr.endswith(wanted), (wanted, actual)
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags, data=snapshot, tz="JST-9")
            assert actual.returncode == 0 and not actual.stderr and actual.stdout == expected_sweep, (
                actual.returncode, actual.stderr[:300],
                next(((case, e, r) for case, e, r in zip(sweep, expected_sweep.splitlines(),
                                                        actual.stdout.splitlines()) if e != r), None))
            print(f"{tag}: {len(ref.stdout.splitlines())} CLI lines, 4 runtime index errors, "
                  f"{len(sweep)} native samples match CPython 3.12.16; 4 out-of-scope literals rejected")


if __name__ == "__main__":
    main()
