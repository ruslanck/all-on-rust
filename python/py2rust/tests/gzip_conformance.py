"""Offline CPython 3.12.16 differential for bounded, single-member gzip."""
import argparse
import gzip
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from gzip import decompress as D
def decompress(wire: bytes) -> bytes:
    return D(wire)
"""
HARNESS = r"""
#[test]
fn differential_gzip() {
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
        if op == 0 {
            let got = DECODE(py_bytes::Bytes::from_slice(wire));
            assert_eq!(got.as_slice(), expected, "valid gzip vector {}", counts[0]);
        } else {
            assert!(py_gzip::decode(wire).is_err(), "bad gzip vector {}", counts[1]);
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""

def gzip_wire(raw, level=6, strategy=zlib.Z_DEFAULT_STRATEGY):
    c = zlib.compressobj(level, zlib.DEFLATED, -15, 8, strategy)
    data = c.compress(raw) + c.flush()
    return b'\x1f\x8b\x08\x00' + b'\x00' * 4 + b'\x00\xff' + data + struct.pack(
        '<II', zlib.crc32(raw), len(raw))

def fixtures(path):
    counts = [0, 0]
    rng = random.Random(58012)
    with path.open('wb') as out:
        def record(op, wire, expected=b''):
            out.write(bytes([op]))
            for value in (wire, expected):
                out.write(struct.pack('<I', len(value)))
                out.write(value)
            counts[op] += 1
        def positive(wire):
            record(0, wire, gzip.decompress(wire))
        payloads = [b'', b'\x00', b'abc' * 10000, bytes(range(256)) * 300,
                    b'a' * 65537, rng.randbytes(70001), b'abc def\n' * 4096,
                    b'\x00' * 32768 + bytes(range(256)) * 128]
        for n in (2, 3, 7, 8, 15, 16, 255, 256, 257, 1024, 4095, 8192, 32767, 32768):
            payloads.append(rng.randbytes(n))
        for _ in range(160):
            n = rng.randrange(1, 1500)
            payloads.append(bytes(rng.randrange(rng.choice((2, 8, 32, 255))) for _ in range(n)))
        for raw in payloads:
            for level, strategy in ((0, zlib.Z_DEFAULT_STRATEGY), (1,zlib.Z_FIXED),
                                    (6,zlib.Z_DEFAULT_STRATEGY), (9,zlib.Z_HUFFMAN_ONLY),
                                    (3,zlib.Z_RLE)):
                positive(gzip_wire(raw, level, strategy))
        normal = gzip.compress(b'gzip optional header\n' * 8, mtime=0)
        # All supported header option combinations, including FTEXT.
        for flags in range(32):
            head = normal[:3] + bytes([flags]) + normal[4:10]
            if flags & 4:
                extra = b'XY\x02\x00ab'
                head += struct.pack('<H', len(extra)) + extra
            if flags & 8:
                head += b'fixture\xff.bin\x00'
            if flags & 16:
                head += b'comment\x00'
            if flags & 2:
                head += struct.pack('<H', zlib.crc32(head) & 0xffff)
            positive(head + normal[10:])
        # Multiple DEFLATE blocks and sync flush transitions.
        c = zlib.compressobj(6,zlib.DEFLATED,-15)
        a,b = rng.randbytes(20000), b'AB' * 50000
        compressed = c.compress(a) + c.flush(zlib.Z_SYNC_FLUSH) + c.compress(b) + c.flush()
        positive(normal[:10] + compressed + struct.pack('<II',zlib.crc32(a+b),len(a+b)))
        positive(gzip_wire(b'x' * 4194304, 9))
        # Stored-block compressor overhead may vary by zlib version: construct
        # exact size-cap member from explicit valid stored blocks.
        raw = b'Z' * (1048576 - 18 - 17 * 5)
        chunks = [raw[i:i+65535] for i in range(0,len(raw),65535)]
        blocks = b''.join(bytes([int(i == len(chunks)-1)]) + struct.pack('<HH',len(chunk),len(chunk)^0xffff)+chunk
                          for i,chunk in enumerate(chunks))
        assert len(chunks) == 16 or len(chunks) == 17
        # If compression overhead leaves room, add a valid FEXTRA field.
        wire = normal[:10] + blocks + struct.pack('<II',zlib.crc32(raw),len(raw))
        gap = 1048576 - len(wire)
        if gap:
            assert gap >= 2
            wire = normal[:3] + b'\x04' + normal[4:10] + struct.pack('<H',gap-2) + b'Q'*(gap-2) + wire[10:]
        assert len(wire)==1048576
        positive(wire)
        record(1, wire+b'\x00')
        # Strict subset rejects otherwise accepted concatenations, padding and empty input.
        record(1,b'')
        record(1,normal+normal)
        record(1,normal+b'\x00')
        record(1,normal+b'x')
        for n in range(1,len(normal)):
            record(1,normal[:n])
        for offset in (0,1,2,-8,-7,-6,-5,-4,-3,-2,-1):
            broken=bytearray(normal);broken[offset]^=1
            record(1,bytes(broken))
        for f in (32,64,128):
            record(1,normal[:3]+bytes([f])+normal[4:])
        head=normal[:3]+b'\x02'+normal[4:10]
        record(1,head+struct.pack('<H',(zlib.crc32(head)^1)&0xffff)+normal[10:])
        record(1,normal[:3]+b'\x04'+normal[4:10]+b'\xff\xff'+normal[10:])
        record(1,normal[:3]+b'\x08'+normal[4:10]+b'x'*30+normal[-8:])
        record(1,normal[:3]+b'\x10'+normal[4:10]+b'x'*30+normal[-8:])
        record(1,normal[:10]+b'\x07'+normal[-8:]) # reserved BTYPE
        record(1,normal[:10]+b'\x01\x02\x00\xff\xffxx'+normal[-8:]) # LEN/NLEN
        too_big=gzip_wire(b'x'*4194305,9)
        record(1,too_big)
        record(1,too_big[:-4]+b'\x00'*4) # false ISIZE cannot bypass actual output limit
        # Random flips: only compare those still valid for CPython when unchanged
        # strict header fields, or explicitly rejected by CPython.
        for _ in range(500):
            broken=bytearray(normal)
            j=rng.randrange(10,len(broken))
            broken[j]^=1<<rng.randrange(8)
            broken=bytes(broken)
            try:
                decoded=gzip.decompress(broken)
            except (OSError, EOFError, zlib.error):
                record(1,broken)
            else:
                record(0,broken,decoded)
    return counts

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc',default='rustc')
    args=parser.parse_args()
    if sys.implementation.name!='cpython' or sys.version_info[:3]!=(3,12,16):
        parser.error('reference requires CPython 3.12.16')
    rustc=shutil.which(args.rustc)
    if not rustc: parser.error('rustc not found')
    rustc=Path(rustc).resolve()
    with tempfile.TemporaryDirectory(prefix='aor-gzip-') as tmp:
        cwd=Path(tmp);src=cwd/'gzipcase.py';rs=cwd/'gzipcase.rs'
        src.write_text(PROGRAM,encoding='utf-8')
        sp.run([sys.executable,'-I',ROOT/'py2rust.py',src,'-o',rs],check=True)
        generated=rs.read_text(encoding='utf-8')
        match=re.search(r'^fn (py_f_\d+_decompress)\(',generated,re.M)
        assert match
        counts=fixtures(cwd/'fixtures.bin')
        rs.write_text(generated+HARNESS.replace('DECODE',match[1]).replace('COUNTS',repr(counts)),encoding='utf-8')
        for opts in ([],['-O']):
            exe=cwd/('oracle.exe' if os.name=='nt' else 'oracle')
            sp.run([rustc,'--edition=2021','--test',*opts,rs,'-o',exe],cwd=cwd,check=True)
            sp.run([exe,'--exact','differential_gzip'],cwd=cwd,env={**os.environ,'PATH':''},check=True,timeout=120)
    print(f'{counts[0]} valid byte comparisons, {counts[1]} rejections; both debug and optimized.')

if __name__=='__main__':
    main()
