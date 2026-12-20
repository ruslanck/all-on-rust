"""Offline UCD 15.0 NFC conformance test over the project's *emitted* Rust code.

Pass the unmodified NormalizationTest.txt from https://www.unicode.org/Public/15.0.0/ucd/.
The test reads data only, does not download anything, and compiles one Rust test binary.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VECTOR_SHA256 = "fb9ac8cc154a80cad6caac9897af55a4e75176af6f4e2bb6edc2bf8b1d57f326"
HARNESS = r"""
#[test]
fn official_nfc_conformance() {
    let path = std::env::var_os("AOR_NFC_VECTORS").expect("missing test vectors");
    let file = std::fs::read_to_string(path).unwrap();
    let mut rows = 0;
    for (index, line) in file.lines().enumerate() {
        let data = line.split('#').next().unwrap().trim();
        if data.is_empty() || data.starts_with('@') { continue; }
        let cells: Vec<String> = data.trim_end_matches(';').split(';').map(|s| {
            s.split_ascii_whitespace().map(|x|
                char::from_u32(u32::from_str_radix(x, 16).unwrap()).unwrap()).collect()
        }).collect();
        assert_eq!(cells.len(), 5);
        // UAX #15 conformance: NFC(c1/c2/c3) == c2; NFC(c4/c5) == c4.
        for (src, dst) in [(0,1), (1,1), (2,1), (3,3), (4,3)] {
            assert_eq!(py_nfc::normalize(cells[src].clone()), cells[dst],
                       "NormalizationTest.txt line {}, column {}", index + 1, src + 1);
        }
        rows += 1;
    }
    assert_eq!(rows, 19074);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vectors", type=Path)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    vectors = args.vectors.resolve()
    # Permit the same text file checked out with Windows line endings.
    normalized = vectors.read_bytes().replace(b"\r\n", b"\n")
    if sha256(normalized).hexdigest() != VECTOR_SHA256:
        parser.error("not the pinned 15.0.0 NormalizationTest.txt")
    compiler = shutil.which(args.rustc)
    if compiler is None:
        parser.error("rustc not found")
    rustc = Path(compiler).absolute()
    with tempfile.TemporaryDirectory(prefix="aor-nfc-vectors-") as work:
        root = Path(work)
        py, rs = root / "case.py", root / "case.rs"
        exe = root / ("case.exe" if os.name == "nt" else "case")
        py.write_text('from unicodedata import normalize\nprint(normalize("NFC", "ok"))\n',
                      encoding="utf-8")
        subprocess.run([sys.executable, "-I", ROOT / "py2rust.py", py, "-o", rs], check=True)
        py.unlink()
        with rs.open("a", encoding="utf-8", newline="\n") as f:
            f.write(HARNESS)
        subprocess.run([rustc, "--edition=2021", "--test", "-O", rs, "-o", exe], cwd=root, check=True)
        subprocess.run([exe, "--exact", "official_nfc_conformance"], cwd=root,
                       env={**os.environ, "PATH": "", "AOR_NFC_VECTORS": str(vectors)}, check=True)
    print("19,074 Unicode 15.0.0 rows; 95,370 NFC comparisons passed.")


if __name__ == "__main__":
    main()
