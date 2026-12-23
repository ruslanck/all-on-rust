"""Offline bounded RFC1950 interoperability checks against CPython 3.12.16."""
import argparse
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
PROGRAM = """from zlib import compress as C, decompress as D
def compress_wire(raw: bytes) -> bytes:
    return C(raw)
def decompress_wire(wire: bytes) -> bytes:
    return D(wire)
"""
HARNESS = r"""
#[test]
fn differential_zlib() {
    fn field<'a>(rest: &mut &'a [u8]) -> &'a [u8] {
        let n = u32::from_le_bytes(rest[..4].try_into().unwrap()) as usize;
        let (part, remaining) = rest[4..].split_at(n);
        *rest = remaining;
        part
    }
    use std::io::Write;
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut rest = file.as_slice();
    let mut counts = [0; 4];
    let mut encoded = std::fs::File::create("encoded.bin").unwrap();
    while let Some((&op, next)) = rest.split_first() {
        rest = next;
        let input = field(&mut rest);
        let expected = field(&mut rest);
        match op {
            0 => {
                let got = DECODE(py_bytes::Bytes::from_slice(input));
                assert_eq!(got.as_slice(), expected, "valid zlib vector {}", counts[0]);
            }
            1 => assert!(py_zlib::decode(input).is_err(), "bad zlib vector {}", counts[1]),
            2 => {
                let got = ENCODE(py_bytes::Bytes::from_slice(input));
                let wire = got.as_slice();
                assert_eq!(wire, py_zlib::encode(input).unwrap());
                assert_eq!(&wire[..2], &[0x78, 0x01]);
                assert_eq!(py_zlib::decode(wire).unwrap(), input);
                encoded.write_all(&(wire.len() as u32).to_le_bytes()).unwrap();
                encoded.write_all(wire).unwrap();
            }
            3 => assert!(py_zlib::encode(input).is_err(), "oversized encoder input"),
            _ => panic!("fixture record"),
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""
MAX_RAW = 4194304
MAX_WIRE = 4198400

def wire(raw, level=6, strategy=zlib.Z_DEFAULT_STRATEGY):
    c = zlib.compressobj(level, zlib.DEFLATED, 15, 8, strategy)
    return c.compress(raw) + c.flush()

def stored(raw, empty_blocks=0):
    chunks = [raw[i:i+65535] for i in range(0,len(raw),65535)] or [b'']
    def block(chunk, final):
        return bytes([int(final)]) + struct.pack('<HH',len(chunk),len(chunk)^0xffff)+chunk
    payload = block(b'', False) * empty_blocks
    payload += b''.join(block(c, i == len(chunks)-1) for i,c in enumerate(chunks))
    return b'\x78\x01' + payload + struct.pack('>I',zlib.adler32(raw))

def fixtures(path):
    counts = [0,0,0,0]
    raws = []
    rng = random.Random(59012)
    with path.open('wb') as out:
        def record(op, src, expected=b''):
            out.write(bytes([op]))
            for value in (src,expected):
                out.write(struct.pack('<I',len(value))); out.write(value)
            counts[op] += 1
        def positive(src):
            record(0, src, zlib.decompress(src))
        payloads = [b'',b'\x00',b'abc'*10000,bytes(range(256))*300,b'a'*65537,
                    rng.randbytes(70001),b'abc def\n'*4096,b'\x00'*32768+bytes(range(256))*128]
        for n in (2,3,7,8,15,16,255,256,257,1024,4095,8192,32767,32768,65534,65535,65536,65537):
            payloads.append(rng.randbytes(n))
        for _ in range(160):
            n=rng.randrange(1,1500)
            payloads.append(bytes(rng.randrange(rng.choice((2,8,32,255))) for _ in range(n)))
        for raw in payloads:
            raws.append(raw); record(2,raw)
            for level,strategy in ((0,zlib.Z_DEFAULT_STRATEGY),(1,zlib.Z_FIXED),
                                   (6,zlib.Z_DEFAULT_STRATEGY),(9,zlib.Z_HUFFMAN_ONLY),(3,zlib.Z_RLE)):
                positive(wire(raw,level,strategy))
        for raw in (b'x'*MAX_RAW, rng.randbytes(MAX_RAW)):
            raws.append(raw); record(2,raw)
            enc=wire(raw)
            assert len(enc)<=MAX_WIRE
            positive(enc)
        record(3,b'x'*(MAX_RAW+1))
        record(1,wire(b'x'*(MAX_RAW+1),9))
        # Reach exact compressed bound with valid empty stored blocks preceding
        # a maximum-size-near payload; no trailing bytes.
        for n in range(MAX_RAW,MAX_RAW-6,-1):
            raw=b'Q'*n
            w=stored(raw)
            gap=MAX_WIRE-len(w)
            if gap>=0 and gap%5==0:
                w=stored(raw,gap//5); break
        assert len(w)==MAX_WIRE
        positive(w); record(1,w+b'\0')
        c=zlib.compressobj()
        a,b=rng.randbytes(20000),b'AB'*50000
        positive(c.compress(a)+c.flush(zlib.Z_SYNC_FLUSH)+c.compress(b)+c.flush())
        normal=wire(b'optional zlib level hint\n'*8)
        # All FLEVEL hints with correct FCHECK.
        for level in range(4):
            flg=level<<6; flg+=(31-((0x78<<8)|flg)%31)%31
            positive(bytes([0x78,flg])+normal[2:])
        record(1,b'')
        record(1,normal+normal);record(1,normal+b'\x00');record(1,normal+b'x')
        for n in range(1,len(normal)):record(1,normal[:n])
        for offset in (0,1,-4,-3,-2,-1):
            broken=bytearray(normal);broken[offset]^=1;record(1,broken)
        # Smaller window and valid preset dictionary are outside this subset.
        small=zlib.compressobj(wbits=9)
        record(1,small.compress(b'window')+small.flush())
        dictionary=b'synthetic dictionary'
        d=zlib.compressobj(zdict=dictionary)
        record(1,d.compress(dictionary)+d.flush())
        record(1,normal[:2]+b'\x07'+normal[-4:]) # reserved BTYPE
        record(1,normal[:2]+b'\x01\x02\x00\xff\xffxx'+normal[-4:]) # invalid LEN/NLEN
        for _ in range(500):
            broken=bytearray(normal);j=rng.randrange(2,len(broken));broken[j]^=1<<rng.randrange(8)
            broken=bytes(broken)
            try:
                dc=zlib.decompressobj();decoded=dc.decompress(broken)+dc.flush()
                if not dc.eof or dc.unused_data or dc.unconsumed_tail:
                    record(1,broken)
                else:
                    record(0,broken,decoded)
            except zlib.error:
                record(1,broken)
    return counts, raws

def validate_encoder(path, raws):
    with path.open('rb') as f:
        for i,raw in enumerate(raws):
            n=struct.unpack('<I',f.read(4))[0];w=f.read(n)
            assert len(w)==n and n<=MAX_WIRE and w==stored(raw), i
            assert zlib.decompress(w)==raw, i
        assert not f.read(1)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc',default='rustc');args=parser.parse_args()
    if sys.implementation.name!='cpython' or sys.version_info[:3]!=(3,12,16):
        parser.error('reference requires CPython 3.12.16')
    rustc=shutil.which(args.rustc)
    if not rustc:parser.error('rustc not found')
    rustc=Path(rustc).resolve()
    with tempfile.TemporaryDirectory(prefix='aor-zlib-') as tmp:
        cwd=Path(tmp);src=cwd/'zlibcase.py';rs=cwd/'zlibcase.rs'
        src.write_text(PROGRAM,encoding='utf-8')
        sp.run([sys.executable,'-I',ROOT/'py2rust.py',src,'-o',rs],check=True)
        generated=rs.read_text(encoding='utf-8')
        enc=re.search(r'^fn (py_f_\d+_compress_wire)\(',generated,re.M)
        dec=re.search(r'^fn (py_f_\d+_decompress_wire)\(',generated,re.M)
        assert enc and dec
        counts,raws=fixtures(cwd/'fixtures.bin')
        rs.write_text(generated+HARNESS.replace('DECODE',dec[1]).replace('ENCODE',enc[1]).replace('COUNTS',repr(counts)),encoding='utf-8')
        for opts in ([],['-O']):
            exe=cwd/('oracle.exe' if os.name=='nt' else 'oracle')
            sp.run([rustc,'--edition=2021','--test',*opts,rs,'-o',exe],cwd=cwd,check=True)
            sp.run([exe,'--exact','differential_zlib'],cwd=cwd,env={**os.environ,'PATH':''},check=True,timeout=120)
            validate_encoder(cwd/'encoded.bin',raws)
    print(f'{counts[0]} valid decode, {counts[1]} decode rejections, {counts[2]} valid encode/interoperability, {counts[3]} encode rejections; both debug and optimized.')

if __name__=='__main__':main()
