"""Offline finite float RGB->HSV parity against CPython 3.12.16 and compiled Rust."""
import argparse
import ast
import colorsys
import itertools
import math
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r"""
mod adapter {
%ADAPTER%
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let rgb: Vec<f64> = line.split_whitespace().map(|x|
            f64::from_bits(u64::from_str_radix(x, 16).unwrap())).collect();
        match adapter::rgb_to_hsv(rgb[0], rgb[1], rgb[2]) {
            Some(adapter::Hsv(h, s, v)) =>
                writeln!(output, "{:016x} {:016x} {:016x}", h.to_bits(), s.to_bits(), v.to_bits()).unwrap(),
            None => writeln!(output, "invalid").unwrap(),
        }
    }
}
"""

def bits(x):
    return struct.pack(">d", x).hex()

def from_bits(x):
    return struct.unpack(">d", x.to_bytes(8, "big"))[0]

def encoded(seq):
    return " ".join(map(bits, seq))

def expected(rgb):
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in rgb):
        return "invalid"
    return encoded(colorsys.rgb_to_hsv(*rgb))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if not __debug__ or sys.implementation.name != "cpython" or sys.version_info[:3] != (3,12,16):
        parser.error("use the pinned CPython 3.12.16 reference without -O")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = opts.converter.resolve()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
    rng = random.Random(51)
    values = [0.0, -0.0, from_bits(1), from_bits(2), from_bits(3), from_bits(0x000fffffffffffff),
              from_bits(0x0010000000000000), math.nextafter(1.0, 0), 1.0, 0.1, 0.25, 0.5, 0.75]
    edges = list(itertools.product(values, repeat=3))
    samples = list(edges)
    for i in range(65536):
        rgb = tuple(from_bits(rng.randrange(0x3ff0000000000001)) for _ in range(3))
        samples.append(rgb)
        if i % 4 == 0:
            samples.append((rgb[0], rgb[1], rgb[0]))
    for _ in range(16384):
        x = rng.random()
        samples.append((x, math.nextafter(x, 0), math.nextafter(x, 1)))
        samples.append(tuple(rng.random() for _ in range(3)))
    for value in [math.inf, -math.inf, math.nan, -1.0, -from_bits(1), math.nextafter(1.0, math.inf), 1.5]:
        for i in range(3):
            rgb = [0.2, 0.3, 0.4]
            rgb[i] = value
            samples.append(tuple(rgb))
    inp = ("\n".join(map(encoded, samples)) + "\n").encode()
    oracle = ("\n".join(map(expected, samples)) + "\n").encode()
    cli = [edges[i] for i in range(0,len(edges),13)] + rng.sample(samples[:-21], 128)
    with tempfile.TemporaryDirectory(prefix="aor-colorsys-") as tmp:
        tmp = Path(tmp)
        def run(args, **kw):
            return subprocess.run([str(x) for x in args], cwd=tmp, env=env, capture_output=True, timeout=90, **kw)
        def build(src, flags):
            result = run([rustc, "--edition=2021", *flags, src, "-o", "native"])
            assert result.returncode == 0, result.stderr.decode()
        def translate(body):
            (tmp/"input.py").write_text(body,encoding="utf-8")
            result = run([sys.executable, converter, "input.py", "-o", "out.rs"])
            assert result.returncode == 0, result.stderr.decode()
        (tmp/"harness.rs").write_text(HARNESS.replace("%ADAPTER%",(ROOT/"native/colorsys.rs").read_text()))
        for mode, flags in [("debug", []), ("optimized", ["-O"])]:
            build("harness.rs", flags)
            result = run(["./native"], input=inp)
            assert result.returncode == 0, result.stderr.decode()
            assert result.stdout == oracle, next((f"mismatch row {i}: {a!r} != {b!r}" for i,(a,b) in enumerate(zip(result.stdout.splitlines(),oracle.splitlines())) if a != b),"length mismatch")
            body = "from colorsys import rgb_to_hsv as rgb\n" + "".join(f"print(rgb{tuple(rgb)!r})\n" for rgb in cli)
            translate(body)
            build("out.rs", flags)
            py = run([sys.executable,"input.py"])
            rs = run(["./native"])
            assert py.returncode == rs.returncode == 0, (py.stderr, rs.stderr)
            # Existing scalar formatter is shortest round-trip, not necessarily
            # CPython's exact decimal tie spelling for every possible binary64.
            # Compare every returned bit pattern after parsing printed tuples.
            pyrows = py.stdout.decode().splitlines(); rsrows = rs.stdout.decode().splitlines()
            assert len(pyrows) == len(rsrows) == len(cli)
            assert [encoded(ast.literal_eval(x)) for x in pyrows] == [encoded(ast.literal_eval(x)) for x in rsrows]
            repr_matches = sum(a == b for a,b in zip(pyrows,rsrows))
            for invalid in ["-0.1", "1.1", "1e308 * 1e308", "(1e308 * 1e308) - (1e308 * 1e308)"]:
                translate("from colorsys import rgb_to_hsv\nprint('before')\nprint(rgb_to_hsv("+invalid+", 0.0, 0.0))\nprint('after')\n")
                build("out.rs", flags)
                rs = run(["./native"])
                assert rs.returncode != 0 and rs.stdout == b"before\n"
                assert b"colorsys.rgb_to_hsv requires finite float inputs in [0, 1]" in rs.stderr
            print(f"{mode}: {len(samples)} native bitwise cases, {len(cli)} CLI tuples ({repr_matches} exact representations), 4 out-of-domain guards")

if __name__ == "__main__":
    main()
