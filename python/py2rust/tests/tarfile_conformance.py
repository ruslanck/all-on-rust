"""Offline USTAR adapter checks with synthetic CPython 3.12.16 fixtures."""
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
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from tarfile import open as O
from io import BytesIO as B
def list_wire(wire: bytes) -> str:
    return str(O(fileobj=B(wire), mode='r:').getnames())
"""
HARNESS = r"""
#[test]
fn differential_tarfile() {
    fn field<'a>(rest: &mut &'a [u8]) -> &'a [u8] {
        let n = u32::from_le_bytes(rest[..4].try_into().unwrap()) as usize;
        let (part, remaining) = rest[4..].split_at(n);
        *rest = remaining;
        part
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut rest = file.as_slice();
    let mut counts = [0; 2];
    while let Some((&op, next)) = rest.split_first() {
        rest = next;
        let wire = field(&mut rest);
        let expected = field(&mut rest);
        match op {
            0 => assert_eq!(LIST(py_bytes::Bytes::from_slice(wire)).as_bytes(), expected),
            1 => assert!(py_tarfile::parse(wire).is_err(), "bad TAR vector {}", counts[1]),
            _ => panic!("fixture record")
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""

def wire_for(records, *, extra=0):
    out = bytearray()
    for name,payload,kind in records:
        i = tarfile.TarInfo(name)
        i.type = kind
        i.size = len(payload)
        i.mtime = 1670000000
        i.uid = 42
        i.gid = 43
        i.uname = "user"
        i.gname = "group"
        out.extend(i.tobuf(tarfile.USTAR_FORMAT, encoding="utf-8", errors="strict"))
        out.extend(payload)
        out.extend(bytes((-len(payload)) % 512))
    return bytes(out)+bytes(1024+extra*512)

def fix_checksum(h):
    h[148:156] = b' '*8
    h[148:156] = f'{sum(h):06o}'.encode()+b'\0 '

def fixtures(path):
    rng = random.Random(632026)
    counts = [0,0]
    with path.open('wb') as file:
        def record(op, wire, expected=b''):
            file.write(bytes([op]))
            for value in (wire, expected):
                file.write(struct.pack('<I', len(value)))
                file.write(value)
            counts[op] += 1
        def positive(wire):
            assert len(wire) <= 65536
            with tarfile.open(fileobj=io.BytesIO(wire), mode='r:') as t:
                record(0, wire, str(t.getnames()).encode())
        def bad(wire): record(1, wire)
        normal = wire_for([("a", b"stored", b'0')])
        positive(normal)
        positive(wire_for([]))
        positive(wire_for([("quote'\\a", b'', b'0'), ('both\'"', b'a', b'0'),
                           ('dir', b'', b'5'), ("./opaque/../file", b'', b'0'),
                           ('dir/sub', b'', b'5'), ('x'*155+'/'+'q'*100, b'', b'0'),
                           ('repeat', b'', b'0'), ('repeat', b'', b'0')]))
        for _ in range(160):
            records = []
            for n in range(rng.randrange(1,10)):
                name = f"item{n}/" + "x"*rng.randrange(1,100)
                kind = rng.choice((b'0', b'5', b'\0'))
                records.append((name, b'' if kind==b'5' else rng.randbytes(rng.randrange(0,999)), kind))
            positive(wire_for(records, extra=rng.randrange(0,5)))
        for n in (0,1,511,512,513,8191,8192,64000):
            positive(wire_for([('x', b'a'*n,b'0')]))
        positive(wire_for([(str(i),b'',b'0') for i in range(126)]))
        bad(wire_for([(str(i),b'',b'0') for i in range(127)]))
        positive(bytes(65536))
        bad(bytes(66048))
        for t in (b'0', b'\0', b'5'):
            positive(wire_for([('x/', b'', t)]))
        h = bytearray(wire_for([('x', b'', b'5')])[:512])
        h[:100] = b'/' + bytes(99)
        h[345:500] = b'p' + bytes(154)
        fix_checksum(h)
        positive(bytes(h)+bytes(1024))
        positive(wire_for([('x'*100, b'', b'5')]))
        for n in (0,1,511,512,513,1023,1024,1535,1536,2047):
            bad(normal[:n])
        bad(normal+b'X')
        bad(normal+b'X'+bytes(511))
        bad(normal+normal)
        for t in (b'1',b'2',b'3',b'4',b'6',b'7',b'x',b'g',b'L',b'K',b'S'):
            bad(wire_for([('x',b'',t)]))
        bad(wire_for([('café',b'',b'0')]))
        bad(wire_for([('line\n',b'',b'0')]))
        for i in range(512):
            h = bytearray(normal)
            h[i] ^= 0x80
            bad(bytes(h))
        # Unsupported features with a correct checksum.
        for offset, value in ((257,b'xxxxx\0'),(263,b'77'),(157,b'link\0'),
                             (500,b'!'),(124,b'\x80'),(100,b'9'),
                             (329,b'0000001\0'),(345,b'\n')):
            h = bytearray(normal[:512])
            h[offset:offset+len(value)] = value
            fix_checksum(h)
            bad(bytes(h)+normal[512:])
        h=bytearray(normal)
        h[518]=1
        bad(bytes(h))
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
    with tempfile.TemporaryDirectory(prefix="aor-tarfile-") as tmp:
        cwd = Path(tmp)
        src = cwd / "tarcase.py"
        rs = cwd / "tarcase.rs"
        src.write_text(PROGRAM, encoding="utf-8")
        sp.run([sys.executable, "-I", ROOT / "py2rust.py", src, "-o", rs], check=True)
        generated = rs.read_text(encoding="utf-8")
        list_fn = re.search(r"^fn (py_f_\d+_list_wire)\(", generated, re.M)[1]
        counts = fixtures(cwd / "fixtures.bin")
        rs.write_text(generated+HARNESS.replace("LIST",list_fn).replace("COUNTS",repr(counts)), encoding="utf-8")
        for opts in ([], ["-O"]):
            exe = cwd / ("oracle.exe" if os.name == "nt" else "oracle")
            sp.run([rustc, "--edition=2021", "--test", *opts, rs, "-o", exe], cwd=cwd, check=True)
            sp.run([exe, "--exact", "differential_tarfile"], cwd=cwd,
                   env={**os.environ, "PATH": ""}, check=True, timeout=120)
    print(f"{counts[0]} name lists, {counts[1]} strict rejects; both debug and optimized.")

if __name__ == "__main__":
    main()
