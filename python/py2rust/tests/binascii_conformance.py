"""Offline byte-for-byte CPython 3.12.16 differential for the narrow hex codec."""
import argparse
import binascii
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
PROGRAM = """from binascii import hexlify, unhexlify

def encode(s: bytes) -> bytes:
    return hexlify(s)

def decode(s: bytes) -> bytes:
    return unhexlify(s)
"""
HARNESS = r"""
#[test]
fn differential_hex() {
    fn field<'a>(rest: &mut &'a [u8]) -> &'a [u8] {
        let n = u32::from_le_bytes(rest[..4].try_into().unwrap()) as usize;
        let (part, remaining) = rest[4..].split_at(n);
        *rest = remaining;
        part
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut rest = file.as_slice();
    let mut counts = [0; 3];
    while let Some((&op, next)) = rest.split_first() {
        rest = next;
        let raw = field(&mut rest);
        let expected = field(&mut rest);
        let input = py_bytes::Bytes::from_slice(raw);
        match op {
            0 => {
                let wire = ENCODE(input);
                assert_eq!(wire.as_slice(), expected, "hexlify vector {}", counts[0]);
                assert_eq!(DECODE(wire).as_slice(), raw, "round trip {}", counts[0]);
            }
            1 => assert_eq!(DECODE(input).as_slice(), expected, "unhexlify vector {}", counts[1]),
            // Let the harness continue after an error. CLI exits and original
            // source locations are checked via the public call in smoke_adapters.
            2 => assert_eq!(py_binascii::decode(raw).unwrap_err().as_bytes(), expected,
                            "unhexlify error vector {}", counts[2]),
            _ => panic!("unknown test record"),
        }
        counts[usize::from(op)] += 1;
    }
    assert_eq!(counts, COUNTS);
}
"""


def pairs():
    for value in product(range(256), repeat=2):
        yield bytes(value)


def payloads():
    yield b''
    yield from (bytes([x]) for x in range(256))
    yield from pairs()
    rng = random.Random(270001)
    for n in (3, 4, 7, 8, 15, 16, 17, 127, 128, 255, 256, 257, 4095, 4096, 65537):
        yield rng.randbytes(n)
    for _ in range(800):
        yield rng.randbytes(rng.randrange(1025))


def wire_data():
    yield b''
    # All one-byte candidates (including odd invalid characters) and all pairs.
    yield from (bytes([x]) for x in range(256))
    yield from pairs()
    for prefix in (b'', b'F', b'a0', b'0ff', b'dEaD', b'?', b'!00'):
        for c in range(256):
            for suffix in (b'', b'A', b'00'):
                yield prefix + bytes([c]) + suffix
    # Longer mixed-case representations from an independent stdlib oracle.
    rng = random.Random(270002)
    alphabet = b'0123456789ABCDEFabcdef'
    for n in (0, 1, 2, 3, 31, 32, 63, 64, 255, 256, 4096, 65536):
        mixed = bytes(rng.choice(alphabet) for _ in range(n))
        yield mixed
        for pad in (b'!', b'\x00', b'\xff', b'\r\n', b' '):
            yield mixed + pad
            yield pad + mixed


def fixtures(path):
    counts = [0, 0, 0]
    with path.open('wb') as out:
        def record(op, raw, expected):
            out.write(bytes([op]))
            for value in (raw, expected):
                out.write(struct.pack('<I', len(value)))
                out.write(value)
            counts[op] += 1

        for raw in payloads():
            record(0, raw, binascii.hexlify(raw))
        for wire in wire_data():
            try:
                raw = binascii.unhexlify(wire)
            except binascii.Error as exc:
                cls = type(exc)
                record(2, wire, f'{cls.__module__}.{cls.__name__}: {exc}'.encode('ascii'))
            else:
                record(1, wire, raw)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc', default='rustc')
    args = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16):
        parser.error('reference requires CPython 3.12.16')
    compiler = shutil.which(args.rustc)
    if compiler is None:
        parser.error('rustc not found')
    rustc = Path(compiler).resolve()
    with tempfile.TemporaryDirectory(prefix='aor-binascii-') as tmp:
        cwd = Path(tmp)
        src, rs = cwd / 'hexcodec.py', cwd / 'hexcodec.rs'
        src.write_text(PROGRAM, encoding='utf-8')
        subprocess.run([sys.executable, '-I', ROOT / 'py2rust.py', src, '-o', rs], check=True)
        generated = rs.read_text(encoding='utf-8')
        counts = fixtures(cwd / 'fixtures.bin')
        harness = HARNESS.replace('COUNTS', repr(counts))
        for name in ('encode', 'decode'):
            match = re.search(r'^fn (py_f_\d+_' + name + r')\(', generated, re.M)
            if not match:
                raise RuntimeError(f'missing translated function: {name}')
            harness = harness.replace(name.upper(), match[1])
        rs.write_text(generated + harness, encoding='utf-8')
        src.unlink()
        for opts in ([], ['-O']):
            exe = cwd / ('oracle.exe' if os.name == 'nt' else 'oracle')
            subprocess.run([rustc, '--edition=2021', '--test', *opts, rs, '-o', exe], cwd=cwd, check=True)
            subprocess.run([exe, '--exact', 'differential_hex'], cwd=cwd, env={**os.environ, 'PATH': ''}, check=True)
    print(f'{counts[0]:,} hexlify/round-trip cases; {counts[1]:,} valid unhexlify; '
          f'{counts[2]:,} exact errors per build. CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
