"""Offline comparison of an emitted Rust score() with CPython 3.12.16, bit for bit."""
import argparse
import difflib
from itertools import product
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from difflib import SequenceMatcher as M
def score(a: str, b: str) -> float:
    return M(None, a, b, autojunk=False).ratio()
"""
HARNESS = r"""
#[test]
fn corpus() {
    fn take<'a>(bytes: &mut &'a [u8], n: usize) -> &'a [u8] {
        let (first, rest) = bytes.split_at(n);
        *bytes = rest;
        first
    }
    fn text(bytes: &mut &[u8]) -> String {
        let n = u32::from_le_bytes(take(bytes, 4).try_into().unwrap()) as usize;
        std::str::from_utf8(take(bytes, n)).unwrap().to_owned()
    }
    let file = std::fs::read("pairs.bin").unwrap();
    let mut bytes = file.as_slice();
    let mut rows = 0;
    while !bytes.is_empty() {
        let a = text(&mut bytes);
        let b = text(&mut bytes);
        let want = u64::from_le_bytes(take(&mut bytes, 8).try_into().unwrap());
        assert_eq!(SCORE(a.clone(), b.clone()).to_bits(), want, "row {rows}: {a:?}, {b:?}");
        rows += 1;
    }
    assert_eq!(rows, COUNT);
}
"""


def pairs():
    # Exhaustive short strings expose directional ties and competing sub-blocks.
    for alphabet, depth in (("ab", 7), ("aé😺", 3)):
        words = ["".join(w) for n in range(depth + 1) for w in product(alphabet, repeat=n)]
        yield from product(words, repeat=2)
    rng = random.Random(21031216)
    alphabet = "ab A\t\r\n\x00ée\u0301中😺\U0010ffff"
    def word(n):
        return "".join(rng.choices(alphabet, k=n))
    for _ in range(1600):
        a, b = word(rng.randrange(75)), word(rng.randrange(75))
        yield a, b
        yield b, a
    for n in (198, 199, 200, 201, 202, 350):
        for unit in ("a", "ab", "aé😺a"):
            a, b = ("x" + unit * n)[:n], ("y" + unit[::-1] * n)[:n]
            yield a, b
            yield b, a
    yield "tide", "diet"
    yield "diet", "tide"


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
    with tempfile.TemporaryDirectory(prefix="aor-seq-") as tmp:
        work = Path(tmp)
        source = work / "score.py"
        rust = work / "score.rs"
        source.write_text(PROGRAM, encoding="utf-8")
        subprocess.run([sys.executable, "-I", ROOT / "py2rust.py", source, "-o", rust], check=True)
        generated = rust.read_text(encoding="utf-8")
        symbol = re.search(r"^fn (py_f_\d+_score)\(", generated, re.M)
        if symbol is None:
            raise RuntimeError("translated score() symbol not found")
        count = 0
        with (work / "pairs.bin").open("wb") as file:
            for a, b in pairs():
                for word in (a, b):
                    raw = word.encode("utf-8")
                    file.write(struct.pack("<I", len(raw)))
                    file.write(raw)
                ratio = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
                file.write(struct.pack("<d", ratio))
                count += 1
        rust.write_text(generated + HARNESS.replace("SCORE", symbol[1]).replace("COUNT", str(count)),
                        encoding="utf-8")
        source.unlink()
        for flags in ([], ["-O"]):
            exe = work / ("test.exe" if os.name == "nt" else "test")
            subprocess.run([rustc, "--edition=2021", "--test", *flags, rust, "-o", exe], cwd=work, check=True)
            subprocess.run([exe, "--exact", "corpus"], cwd=work, env=dict(os.environ, PATH=""), check=True)
    print(f"{count:,} input pairs matched CPython 3.12.16 exactly, both debug and optimized")


if __name__ == "__main__":
    main()
