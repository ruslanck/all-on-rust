"""Offline bounded bzip2 stream checks against CPython 3.12.16."""
import argparse
import bz2
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = """from bz2 import decompress as D
def decompress_wire(wire: bytes) -> bytes:
    return D(wire)
"""
HARNESS = r"""
#[test]
fn differential_bz2() {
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
            0 => {
                let got = DECODE(py_bytes::Bytes::from_slice(wire));
                assert_eq!(got.as_slice(), expected, "valid bzip2 vector {}", counts[0]);
            }
            1 => assert!(py_bz2::decode(wire).is_err(), "bad bzip2 vector {}", counts[1]),
            _ => panic!("fixture record")
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""
MAX_RAW = 4194304
MAX_WIRE = 4300000
EOS = f"{0x177245385090:048b}"

def bits(data):
    return "".join(f"{x:08b}" for x in data)

def bytes_from_bits(src):
    src += "0" * (-len(src) % 8)
    return bytes(int(src[i:i+8], 2) for i in range(0,len(src),8))

def blocks_wire(raw, count):
    # Concatenate encoded blocks at bit boundaries, NOT separate streams.
    src = bits(bz2.compress(raw, compresslevel=1))
    eos_at = src.rfind(EOS)
    assert eos_at > 32 and 0 <= len(src) - eos_at - 80 < 8
    block = src[32:eos_at]
    crc = int(block[48:80], 2)
    combined = 0
    for _ in range(count):
        combined = (((combined << 1) | (combined >> 31)) & 0xffffffff) ^ crc
    return bytes_from_bits(src[:32] + block * count + EOS + f"{combined:032b}")

def fixtures(path):
    counts = [0,0]
    rng = random.Random(60012)
    with path.open('wb') as out:
        def record(op, src, expected=b''):
            out.write(bytes([op]))
            for value in (src,expected):
                out.write(struct.pack('<I',len(value))); out.write(value)
            counts[op] += 1
        def positive(src):
            record(0, src, bz2.decompress(src))
        def negative(src):
            record(1, src)
        payloads = [b'',b'\x00',b'abc'*10000,bytes(range(256))*300,b'a'*65537,
                    rng.randbytes(70001),b'abc def\n'*4096,b'\x00'*32768+bytes(range(256))*128]
        for n in (2,3,4,5,7,8,15,16,254,255,256,257,258,259,260,1024,4095,8192,
                  32767,32768,99980,99981,99982,99999,100000,100001,100020):
            payloads.append(rng.randbytes(n))
        for n in range(1,1024,19):
            payloads.append(b'a'*n+b'b'*n+b'c'+b'\0'*n)
        for _ in range(110):
            n=rng.randrange(1,1500)
            alphabet=rng.choice((2,8,32,255,256))
            payloads.append(bytes(rng.randrange(alphabet) for _ in range(n)))
        for raw in payloads:
            for level in (1,2,4,7,9):
                positive(bz2.compress(raw, compresslevel=level))
        # Ordinary multi-block streams at different levels and exact output cap.
        for n,level in ((350001,1),(560000,2),(950003,9),(MAX_RAW,1)):
            positive(bz2.compress(rng.randbytes(n),compresslevel=level))
        positive(bz2.compress(b'x'*MAX_RAW))
        negative(bz2.compress(b'x'*(MAX_RAW+1)))
        negative(b'B'*(MAX_WIRE+1))
        positive(blocks_wire(b'Z',4096))
        too_many=blocks_wire(b'Z',4097)
        assert bz2.decompress(too_many)==b'Z'*4097
        negative(too_many)

        normal=bz2.compress(b'ordinary bzip2 stream\0'*24)
        negative(b'')
        negative(normal+normal)
        negative(normal+b'\x00')
        negative(normal+b'x')
        for n in range(1,len(normal)):negative(normal[:n])
        for offset in (0,1,2,3,4,5,6,7,8,9,10,11,12,13):
            broken=bytearray(normal);broken[offset]^=1
            if offset==3 and broken[3] in range(ord('1'),ord('9')+1):continue
            negative(bytes(broken))
        # Legacy randomized flag at bit 112, origin pointer at 113..136.
        broken=bytearray(normal);broken[14]|=128;negative(bytes(broken))
        src=bits(normal);negative(bytes_from_bits(src[:113]+'1'*24+src[137:]))
        eos_at=src.rfind(EOS)
        assert eos_at>32 and 0<=len(src)-eos_at-80<8
        pos=eos_at+48
        negative(bytes_from_bits(src[:pos]+('1' if src[pos]=='0' else '0')+src[pos+1:]))
        # Strictly reject nonzero padding even when the reference ignores it.
        if len(src)>eos_at+80:
            negative(bytes_from_bits(src[:-1]+'1'))
        for _ in range(500):
            broken=bytearray(normal);j=rng.randrange(4,len(broken));broken[j]^=1<<rng.randrange(8)
            broken=bytes(broken)
            try:
                dc=bz2.BZ2Decompressor();decoded=dc.decompress(broken, max_length=MAX_RAW+1)
                if not dc.eof or dc.unused_data or len(decoded)>MAX_RAW:
                    negative(broken)
                else:
                    # Some libbz2-accepted mutations are intentionally excluded
                    # (nonzero padding and unused selectors). They are checked
                    # separately above; avoid assuming acceptance of mutations.
                    if broken==normal: record(0,broken,decoded)
            except (OSError, EOFError):
                negative(broken)
    return counts

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc',default='rustc');args=parser.parse_args()
    if sys.implementation.name!='cpython' or sys.version_info[:3]!=(3,12,16):
        parser.error('reference requires CPython 3.12.16')
    rustc=shutil.which(args.rustc)
    if not rustc:parser.error('rustc not found')
    rustc=Path(rustc).resolve()
    with tempfile.TemporaryDirectory(prefix='aor-bz2-') as tmp:
        cwd=Path(tmp);src=cwd/'bz2case.py';rs=cwd/'bz2case.rs'
        src.write_text(PROGRAM,encoding='utf-8')
        sp.run([sys.executable,'-I',ROOT/'py2rust.py',src,'-o',rs],check=True)
        generated=rs.read_text(encoding='utf-8')
        dec=re.search(r'^fn (py_f_\d+_decompress_wire)\(',generated,re.M)
        assert dec
        counts=fixtures(cwd/'fixtures.bin')
        rs.write_text(generated+HARNESS.replace('DECODE',dec[1]).replace('COUNTS',repr(counts)),encoding='utf-8')
        for opts in ([],['-O']):
            exe=cwd/('oracle.exe' if os.name=='nt' else 'oracle')
            sp.run([rustc,'--edition=2021','--test',*opts,rs,'-o',exe],cwd=cwd,check=True)
            sp.run([exe,'--exact','differential_bz2'],cwd=cwd,env={**os.environ,'PATH':''},check=True,timeout=120)
    print(f'{counts[0]} valid decode, {counts[1]} decode rejections; both debug and optimized.')

if __name__=='__main__':main()
