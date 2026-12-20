"""Offline byte-for-byte pprint.pformat differential test. Oracle: CPython 3.12.16."""
import argparse
from itertools import product
import os
from pathlib import Path
import pprint
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from pprint import pformat
def pair(left: int, right: int, w: int) -> str:
    return pformat([left, right], width=w)
"""
LO, HI = -(1 << 127), (1 << 127) - 1
HARNESS = r"""
#[test]
fn corpus() {
    fn take<'a>(input: &mut &'a [u8], n: usize) -> &'a [u8] {
        let (part, rest) = input.split_at(n);
        *input = rest;
        part
    }
    fn count(input: &mut &[u8]) -> usize {
        u32::from_le_bytes(take(input, 4).try_into().unwrap()) as usize
    }
    fn int(input: &mut &[u8]) -> i128 {
        i128::from_le_bytes(take(input, 16).try_into().unwrap())
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut input = file.as_slice();
    let mut i = 0;
    while !input.is_empty() {
        let n = count(&mut input);
        let values: Vec<i128> = (0..n).map(|_| int(&mut input)).collect();
        let width = int(&mut input);
        let out_len = count(&mut input);
        let expected = take(&mut input, out_len);
        if let [a, b] = values.as_slice() {
            assert_eq!(PAIR(*a, *b, width).as_bytes(), expected, "generated pair(), case {i}");
        }
        let list = py_rt::IntList::new(values);
        assert_eq!(py_pretty::pformat(list, width, (1, 1)).as_bytes(), expected, "case {i}");
        i += 1;
    }
    assert_eq!(i, COUNT);
}
"""


def vectors():
    # The brackets, minus signs, digit transitions, and ', ' are all counted.
    for n in range(5):
        for items in product((-10, 0, 9, 10), repeat=n):
            yield list(items)
    for n in (1, 2, 3, 25, 26, 27, 79, 80, 81, 200):
        yield [0] * n
        yield [LO, HI, -1, 0, 1] * n
    rng = random.Random(22031216)
    for _ in range(175):
        yield [rng.randrange(LO, HI + 1) for _ in range(rng.randrange(61))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 16):
        parser.error("this reference test requires CPython 3.12.16")
    rustc = shutil.which(args.rustc)
    if not rustc:
        parser.error("rustc not found")
    rustc = str(Path(rustc).resolve())
    with tempfile.TemporaryDirectory(prefix="aor-pprint-") as tmp:
        work = Path(tmp)
        source, rust = work / "fmt.py", work / "fmt.rs"
        source.write_text(PROGRAM, encoding="utf-8")
        subprocess.run([sys.executable, "-I", ROOT / "py2rust.py", source, "-o", rust], check=True)
        generated = rust.read_text(encoding="utf-8")
        symbol = re.search(r"^fn (py_f_\d+_pair)\(", generated, re.M)
        if symbol is None:
            raise RuntimeError("translated pair() symbol not found")
        count = 0
        with (work / "fixtures.bin").open("wb") as file:
            for xs in vectors():
                length = len(repr(xs))
                widths = sorted({LO, -100, -1, 1, 2, 3, 16, 79, 80, 81, HI,
                                 length - 1, length, length + 1})
                data = struct.pack("<I", len(xs)) + b"".join(x.to_bytes(16, "little", signed=True) for x in xs)
                for w in widths:
                    out = pprint.pformat(xs, width=w).encode("ascii")
                    file.write(data)
                    file.write(w.to_bytes(16, "little", signed=True))
                    file.write(struct.pack("<I", len(out)))
                    file.write(out)
                    count += 1
        rust.write_text(generated + HARNESS.replace("PAIR", symbol[1]).replace("COUNT", str(count)),
                        encoding="utf-8")
        source.unlink()
        for flags in ([], ["-O"]):
            exe = work / ("test.exe" if os.name == "nt" else "test")
            subprocess.run([rustc, "--edition=2021", "--test", *flags, rust, "-o", exe], cwd=work, check=True)
            subprocess.run([exe, "--exact", "corpus"], cwd=work, env=dict(os.environ, PATH=""), check=True)
    print(f"{count:,} signed-width/list cases matched CPython 3.12.16 byte-for-byte, debug and optimized")


if __name__ == "__main__":
    main()
