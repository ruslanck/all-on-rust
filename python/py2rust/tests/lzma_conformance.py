"""Offline bounded XZ stream checks against CPython 3.12.16."""
import argparse
import lzma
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
PROGRAM = """from lzma import decompress as D
def decompress_wire(wire: bytes) -> bytes:
    return D(wire)
"""
HARNESS = r"""
#[test]
fn differential_lzma() {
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
                assert_eq!(got.as_slice(), expected, "valid XZ vector {}", counts[0]);
            }
            1 => assert!(py_lzma::decode(wire).is_err(), "bad XZ vector {}", counts[1]),
            _ => panic!("fixture record")
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""
MAX_RAW = 4194304
MAX_WIRE = 4300000

def vli(v):
    out=bytearray()
    while v>=128:
        out.append((v&127)|128);v>>=7
    out.append(v);return bytes(out)

def with_crc(data):
    import zlib
    return data+struct.pack('<I',zlib.crc32(data))

def wrap_blocks(blocks):
    # blocks hold (padded block bytes, unpadded size, uncompressed size)
    flags=b'\0\0'
    index=b'\0'+vli(len(blocks))+b''.join(vli(n)+vli(u) for _,n,u in blocks)
    index=with_crc(index+b'\0'*(-len(index)%4))
    footer=struct.pack('<I',len(index)//4-1)+flags
    import zlib
    return b'\xfd7zXZ\0'+with_crc(flags)+b''.join(b for b,_,_ in blocks)+index+struct.pack('<I',zlib.crc32(footer))+footer+b'YZ'

def raw_block(chunks):
    h=with_crc(b'\x02\x00\x21\x01\x00\x00\x00\x00')
    raw=b''.join(chunks)+b'\0'
    return h+raw+b'\0'*(-len(raw)%4),len(h)+len(raw),len(chunks)

def fixtures(path):
    counts=[0,0];rng=random.Random(61012)
    with path.open('wb') as out:
        def record(op,src,expected=b''):
            out.write(bytes([op]))
            for value in (src,expected):
                out.write(struct.pack('<I',len(value)));out.write(value)
            counts[op]+=1
        def positive(src):
            record(0,src,lzma.decompress(src))
        def negative(src):
            record(1,src)
        payloads=[b'',b'\0',b'hello world'*50,bytes(range(256))*257,b'a'*65537,
                  b'abc def\n'*4096,b'\0'*32768+bytes(range(256))*128]
        for n in (2,3,7,8,15,16,254,255,256,257,1024,4095,8192,32767,32768,65535,65536,65537):
            payloads.append(rng.randbytes(n))
        for _ in range(120):
            n=rng.randrange(1,1200);alphabet=rng.choice((2,8,32,255,256))
            payloads.append(bytes(rng.randrange(alphabet) for _ in range(n)))
        for raw in payloads:
            for check in (lzma.CHECK_NONE,lzma.CHECK_CRC32,lzma.CHECK_CRC64):
                positive(lzma.compress(raw,check=check,preset=1))
        for lc in range(5):
            for lp in range(5-lc):
                for pb in range(5):
                    raw=bytes(range(256))*5+b'abcd'*999
                    positive(lzma.compress(raw,filters=[dict(id=lzma.FILTER_LZMA2,dict_size=4096,lc=lc,lp=lp,pb=pb)]))
        for n in (350001,950003,MAX_RAW):
            positive(lzma.compress(rng.randbytes(n),preset=1))
        positive(lzma.compress(b'x'*MAX_RAW,preset=1))
        negative(lzma.compress(b'x'*(MAX_RAW+1),preset=1))
        negative(b'X'*(MAX_WIRE+1))
        b=raw_block([b'\x01\x00\x00A'])
        positive(wrap_blocks([b]*4096))
        bad=wrap_blocks([b]*4097);assert lzma.decompress(bad)==b'A'*4097;negative(bad)
        b=raw_block([b'\x01\x00\x00A']+[b'\x02\x00\x00A']*65535)
        positive(wrap_blocks([b]))
        b=raw_block([b'\x01\x00\x00A']+[b'\x02\x00\x00A']*65536)
        bad=wrap_blocks([b]);assert lzma.decompress(bad)==b'A'*65537;negative(bad)
        normal=lzma.compress(b'ordinary XZ stream\0'*24,preset=1)
        negative(b'');negative(normal+normal);negative(normal+b'\0'*4);negative(normal+b'x')
        for n in range(1,len(normal)):negative(normal[:n])
        negative(lzma.compress(b'abc',format=lzma.FORMAT_ALONE))
        negative(lzma.compress(b'abc',check=lzma.CHECK_SHA256))
        negative(lzma.compress(b'abc'*500,filters=[dict(id=lzma.FILTER_DELTA,dist=1),dict(id=lzma.FILTER_LZMA2,dict_size=4096)]))
        for _ in range(600):
            broken=bytearray(normal);j=rng.randrange(len(broken));
            if 12<=j<24:continue
            broken[j]^=1<<rng.randrange(8)
            broken=bytes(broken)
            try:
                dc=lzma.LZMADecompressor();decoded=dc.decompress(broken,max_length=MAX_RAW+1)
                if not dc.eof or dc.unused_data or len(decoded)>MAX_RAW:negative(broken)
            except (lzma.LZMAError,EOFError):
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
    with tempfile.TemporaryDirectory(prefix='aor-lzma-') as tmp:
        cwd=Path(tmp);src=cwd/'lzmacase.py';rs=cwd/'lzmacase.rs'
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
            sp.run([exe,'--exact','differential_lzma'],cwd=cwd,env={**os.environ,'PATH':''},check=True,timeout=120)
    print(f'{counts[0]} valid decode, {counts[1]} decode rejections; both debug and optimized.')

if __name__=='__main__':main()
