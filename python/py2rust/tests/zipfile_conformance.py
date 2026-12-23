"""Offline ZIP32 adapter checks with synthetic CPython 3.12.16 fixtures."""
import argparse
import io
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from zipfile import ZipFile as Z
from io import BytesIO as B
def list_wire(wire: bytes) -> str:
    return str(Z(B(wire)).namelist())
def read_wire(wire: bytes, name: str) -> bytes:
    return Z(B(wire)).read(name)
"""
HARNESS = r"""
#[test]
fn differential_zipfile() {
    fn field<'a>(rest: &mut &'a [u8]) -> &'a [u8] {
        let n = u32::from_le_bytes(rest[..4].try_into().unwrap()) as usize;
        let (part, remaining) = rest[4..].split_at(n);
        *rest = remaining;
        part
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut rest = file.as_slice();
    let mut counts = [0; 4];
    while let Some((&op, next)) = rest.split_first() {
        rest = next;
        let wire = field(&mut rest);
        let name = std::str::from_utf8(field(&mut rest)).unwrap();
        let expected = field(&mut rest);
        match op {
            0 => assert_eq!(LIST(py_bytes::Bytes::from_slice(wire)).as_bytes(), expected),
            1 => assert_eq!(READ(py_bytes::Bytes::from_slice(wire), name.to_owned()).as_slice(), expected),
            2 => assert!(py_zipfile::parse(wire).is_err(), "bad ZIP vector {}", counts[2]),
            3 => {
                let entries = py_zipfile::parse(wire).expect("structurally valid");
                assert!(py_zipfile::read_entry(wire, &entries, name).is_err(), "bad read vector {}", counts[3])
            }
            _ => panic!("fixture record")
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""

def wire_for(records, *, level=6):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compresslevel=level) as z:
        for name, payload, method in records:
            entry = zipfile.ZipInfo(name)
            z.writestr(entry, payload, compress_type=method, compresslevel=level)
    return out.getvalue()

def fixtures(path):
    rng = random.Random(62026)
    counts = [0] * 4
    with path.open("wb") as file:
        def record(op, wire, name="", expected=b""):
            file.write(bytes([op]))
            for value in (wire, name.encode(), expected):
                file.write(struct.pack("<I", len(value)))
                file.write(value)
            counts[op] += 1
        def positive(wire):
            assert len(wire) <= 65536
            with zipfile.ZipFile(io.BytesIO(wire)) as z:
                record(0, wire, expected=str(z.namelist()).encode())
                for name in z.namelist():
                    record(1, wire, name, z.read(name))
        def bad(wire):
            record(2, wire)
        pos = wire_for([("a", b"stored", 0), ("dir/a'\\b", b"abc" * 100, 8),
                        ('both\'"', b"", 8), ("../opaque", b"data", 0)])
        positive(pos)
        positive(wire_for([]))
        for _ in range(120):
            records = [(f"{i}-a.txt", rng.randbytes(rng.randrange(0, 1000)), rng.choice((0, 8)))
                       for i in range(rng.randrange(1, 8))]
            positive(wire_for(records, level=rng.randrange(10)))
        for n in (1, 2, 8, 255, 256, 4095, 8192, 32768, 65536, 4194304):
            positive(wire_for([("deflate", (b"abcd" * ((n + 3)//4))[:n], 8)]))
        positive(wire_for([("n", b"a" * (65536 - 100), 0)]))  # exact wire size
        positive(wire_for([("a" * 1024, b"z", 8)]))
        positive(wire_for([(str(i), b"", 0) for i in range(256)]))
        bad(wire_for([("x", b"a" * (65537 - 100), 0)]))
        bad(wire_for([("a"*1025, b"", 0)]))
        bad(wire_for([(str(i), b"", 0) for i in range(257)]))
        bad(wire_for([("x", b"x" * 4194305, 8)]))
        bad(wire_for([("café", b"x", 8)]))
        bad(wire_for([("ctrl\n", b"x", 0)]))
        # Immutable source offset/length and EOCD/central/local guards.
        for n in range(len(pos)):
            bad(pos[:n])
        bad(pos + b"\0")
        bad(b"SFX" + pos)
        normal = wire_for([("a", b"hello", 0)])
        central = normal.index(b"PK\x01\x02")
        eocd = len(normal)-22
        for offset in (0, 4, 6, 8, 10, 14, 18, 22, 26, 28,
                       central, central+6, central+8, central+10, central+12,
                       central+16, central+20, central+24, central+28,
                       central+30, central+32, central+34, central+42,
                       eocd, eocd+4, eocd+6, eocd+8, eocd+10,
                       eocd+12, eocd+16, eocd+20):
            for bit in (1, 128):
                x = bytearray(normal)
                x[offset] ^= bit
                bad(bytes(x))
        # Read-time failures are separate from archive-open framing.
        damaged = bytearray(normal)
        damaged[31] ^= 1
        record(0, damaged, expected=b"['a']")
        record(3, damaged, "a")
        record(3, normal, "missing")
        d = wire_for([("a", b"hello"*128, 8)])
        c = d.index(b"PK\x01\x02")
        for size in (1, 640+1):
            x = bytearray(d)
            struct.pack_into("<I", x, 22, size)
            struct.pack_into("<I", x, c+24, size)
            record(3, x, "a")
        # Structurally compatible but unsupported archive & member comments/extra.
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.comment = b"comment"
            z.writestr("a", b"x")
        bad(b.getvalue())
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            i = zipfile.ZipInfo("a")
            i.extra = b"\x00\x00\x00\x00"
            z.writestr(i, b"x")
        bad(b.getvalue())
    return counts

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
    with tempfile.TemporaryDirectory(prefix="aor-zipfile-") as tmp:
        cwd = Path(tmp)
        src = cwd / "zipcase.py"
        rs = cwd / "zipcase.rs"
        src.write_text(PROGRAM, encoding="utf-8")
        sp.run([sys.executable, "-I", ROOT / "py2rust.py", src, "-o", rs], check=True)
        generated = rs.read_text(encoding="utf-8")
        list_fn = re.search(r"^fn (py_f_\d+_list_wire)\(", generated, re.M)[1]
        read_fn = re.search(r"^fn (py_f_\d+_read_wire)\(", generated, re.M)[1]
        counts = fixtures(cwd / "fixtures.bin")
        rs.write_text(generated+HARNESS.replace("LIST",list_fn).replace("READ",read_fn)
                      .replace("COUNTS",repr(counts)), encoding="utf-8")
        for opts in ([], ["-O"]):
            exe = cwd / ("oracle.exe" if os.name == "nt" else "oracle")
            sp.run([rustc, "--edition=2021", "--test", *opts, rs, "-o", exe], cwd=cwd, check=True)
            sp.run([exe, "--exact", "differential_zipfile"], cwd=cwd,
                   env={**os.environ, "PATH": ""}, check=True, timeout=120)
    print(f"{counts[0]} name lists, {counts[1]} member reads, {counts[2]} open rejects, {counts[3]} read rejects; both debug and optimized.")

if __name__ == "__main__":
    main()
