"""Offline CPython 3.12.16 differential for the narrow RFC 4648 bytes adapter.

All valid cases call real translated Python functions in native Rust. Malformed
input is checked against the exact strict decoder error without spawning one
process per invalid vector; smoke_adapters additionally exercises the actual CLI
error exit and location. No packages, network, or caller source are executed.
"""
import argparse
import base64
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
PROGRAM = """from base64 import b64encode, b64decode

def encode(s: bytes) -> bytes:
    return b64encode(s)

def decode(s: bytes) -> bytes:
    return b64decode(s, validate=True)

def show(s: bytes) -> str:
    return str(s)
"""
HARNESS = r"""
#[test]
fn codec_vectors() {
    fn field<'a>(input: &mut &'a [u8]) -> &'a [u8] {
        let n = u32::from_le_bytes(input[..4].try_into().unwrap()) as usize;
        let (part, rest) = input[4..].split_at(n);
        *input = rest;
        part
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut input = file.as_slice();
    let mut cases = 0;
    while !input.is_empty() {
        let op = input[0];
        input = &input[1..];
        let raw = field(&mut input);
        let expected = field(&mut input);
        let val = py_bytes::Bytes::from_slice(raw);
        match op {
            0 => {
                let wire = ENCODE(val.clone());
                assert_eq!(wire.as_slice(), expected, "encode {cases}");
                assert_eq!(DECODE(wire).as_slice(), raw, "round trip {cases}");
                assert_eq!(SHOW(val).as_bytes(), field(&mut input), "bytes repr {cases}");
            }
            1 => assert_eq!(DECODE(val).as_slice(), expected, "strict decode {cases}"),
            2 => assert_eq!(py_base64::decode_strict(raw).unwrap_err().as_bytes(),
                            expected, "strict error {cases}"),
            _ => panic!("bad fixture"),
        }
        cases += 1;
    }
    assert_eq!(cases, COUNT);
}
"""


def raw_vectors():
    yield b''
    for n in (1, 2):
        for chunk in product(range(256), repeat=n):
            yield bytes(chunk)
    rng = random.Random(260026)
    for n in (3, 4, 5, 6, 7, 8, 57, 58, 76, 77, 255, 256, 257, 1024, 65_537):
        yield rng.randbytes(n)
    for _ in range(2500):
        yield rng.randbytes(rng.randrange(513))


def wire_vectors():
    # Cover every two/three-sextet padded suffix, including noncanonical
    # low bits which strict CPython 3.12.16 validates then discards.
    alphabet = b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
    for width in (2, 3):
        for digits in product(alphabet, repeat=width):
            yield bytes(digits) + b'=' * (4 - width)
    # Exhaust structural tokens with valid, invalid and padding transitions.
    for n in range(8):
        for token in product(b'A/=!\xff', repeat=n):
            yield bytes(token)
    # Every byte in each slot where CPython might choose a different error.
    for prefix in (b'', b'A', b'AA', b'AAA', b'AAAA', b'A=', b'AA=', b'AA==', b'AAA='):
        for c in range(256):
            for suffix in (b'', b'=', b'A', b'!!'):
                yield prefix + bytes([c]) + suffix
    yield b'A' * 8193  # exercise the data-character count diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc', default='rustc')
    args = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16):
        parser.error('reference requires CPython 3.12.16')
    tool = shutil.which(args.rustc)
    if tool is None:
        parser.error('rustc not found')
    rustc = Path(tool).resolve()
    encoded = valid = invalid = 0
    with tempfile.TemporaryDirectory(prefix='aor-base64-') as tmp:
        cwd = Path(tmp)
        src, rs = cwd / 'codec.py', cwd / 'codec.rs'
        src.write_text(PROGRAM, encoding='utf-8')
        subprocess.run([sys.executable, '-I', ROOT / 'py2rust.py', src, '-o', rs], check=True)
        generated = rs.read_text(encoding='utf-8')
        harness = HARNESS
        for name in ('encode', 'decode', 'show'):
            symbol = re.search(r'^fn (py_f_\d+_' + name + r')\(', generated, re.M)
            if not symbol:
                raise RuntimeError(f'missing translated {name} function')
            harness = harness.replace(name.upper(), symbol[1])
        with (cwd / 'fixtures.bin').open('wb') as f:
            def field(data):
                f.write(struct.pack('<I', len(data)))
                f.write(data)
            for raw in raw_vectors():
                f.write(b'\x00')
                field(raw)
                field(base64.b64encode(raw))
                field(str(raw).encode('ascii'))
                encoded += 1
            for wire in wire_vectors():
                try:
                    expected = base64.b64decode(wire, validate=True)
                except binascii.Error as exc:
                    expected = f'{type(exc).__module__}.{type(exc).__name__}: {exc}'.encode('ascii')
                    f.write(b'\x02')
                    invalid += 1
                else:
                    f.write(b'\x01')
                    valid += 1
                field(wire)
                field(expected)
        rs.write_text(generated + harness.replace('COUNT', str(encoded + valid + invalid)), encoding='utf-8')
        src.unlink()
        for opts in ([], ['-O']):
            exe = cwd / ('oracle.exe' if os.name == 'nt' else 'oracle')
            subprocess.run([rustc, '--edition=2021', '--test', *opts, rs, '-o', exe], cwd=cwd, check=True)
            subprocess.run([exe, '--exact', 'codec_vectors'], cwd=cwd, env={**os.environ, 'PATH': ''}, check=True)
    print(f'{encoded:,} encode/round-trip/bytes-repr cases; '
          f'{valid:,} valid strict decodes; {invalid:,} exact strict errors per build. '
          'CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
