"""Offline byte-for-byte comparison of a translated predicate on every Unicode scalar."""
import argparse
import os
from pathlib import Path
import re
import shutil
import stringprep
import subprocess
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from stringprep import in_table_a1 as member
def classify(s: str) -> bool:
    return member(s)
"""
HARNESS = r"""
#[test]
fn all_scalars() {
    // Fixture is independent of the generated interval representation.
    let expected = std::fs::read("a1-oracle.bin").unwrap();
    let mut i = 0;
    for cp in 0..=0x10ffff {
        let Some(ch) = char::from_u32(cp) else { continue; };
        assert_eq!(u8::from(CLASSIFY(ch.to_string())), expected[i], "U+{cp:04X}");
        i += 1;
    }
    assert_eq!(i, expected.len());
    assert_eq!(i, 1_112_064);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if (sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 16)
            or unicodedata.ucd_3_2_0.unidata_version != "3.2.0"):
        parser.error("this reference test requires CPython 3.12.16 with UCD 3.2.0")
    rustc = shutil.which(args.rustc)
    if not rustc:
        parser.error("rustc not found")
    rustc = Path(rustc).resolve()
    with tempfile.TemporaryDirectory(prefix="aor-a1-") as tmp:
        work = Path(tmp)
        source, rust = work / "classify.py", work / "classify.rs"
        source.write_text(PROGRAM, encoding="utf-8")
        subprocess.run([sys.executable, "-I", ROOT / "py2rust.py", source, "-o", rust], check=True)
        generated = rust.read_text(encoding="utf-8")
        symbol = re.search(r"^fn (py_f_\d+_classify)\(", generated, re.M)
        if symbol is None:
            raise RuntimeError("translated classify() symbol not found")
        expected = bytes(stringprep.in_table_a1(chr(cp))
                         for cp in range(0x110000) if not 0xD800 <= cp <= 0xDFFF)
        if len(expected) != 1_112_064 or sum(expected) != 879_309:
            raise RuntimeError("unexpected standard-library membership counts")
        (work / "a1-oracle.bin").write_bytes(expected)
        rust.write_text(generated + HARNESS.replace("CLASSIFY", symbol[1]), encoding="utf-8")
        source.unlink()
        for flags in ([], ["-O"]):
            exe = work / ("test.exe" if os.name == "nt" else "test")
            subprocess.run([rustc, "--edition=2021", "--test", *flags, rust, "-o", exe], cwd=work, check=True)
            subprocess.run([exe, "--exact", "all_scalars"], cwd=work, env=dict(os.environ, PATH=""), check=True)
    print("1,112,064 Unicode scalars matched CPython 3.12.16 stringprep.in_table_a1, debug and optimized")


if __name__ == "__main__":
    main()
