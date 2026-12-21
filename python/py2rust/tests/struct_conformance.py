"""Offline integer struct differential: real translated pack/unpack, CPython 3.12.16."""
import argparse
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
FORMATS = ("<I", ">I", "<h")
HARNESS = r"""
#[test]
fn differential_struct() {
    fn field<'a>(rest: &mut &'a [u8]) -> &'a [u8] {
        let n = u32::from_le_bytes(rest[..4].try_into().unwrap()) as usize;
        let (part, remaining) = rest[4..].split_at(n);
        *rest = remaining;
        part
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut rest = file.as_slice();
    let mut counts = [0; 4];
    while rest.len() >= 2 {
        let op = rest[0]; let id = rest[1]; rest = &rest[2..];
        let raw = field(&mut rest);
        let expected = field(&mut rest);
        let fmt = [py_struct::Format::U32Le, py_struct::Format::U32Be,
                   py_struct::Format::I16Le][usize::from(id)];
        let pack: fn(i128) -> py_bytes::Bytes = [PACK0, PACK1, PACK2][usize::from(id)];
        let unpack: fn(py_bytes::Bytes) -> i128 = [FIELD0, FIELD1, FIELD2][usize::from(id)];
        match op {
            0 => {
                let v = i128::from_le_bytes(raw.try_into().unwrap());
                let b = pack(v);
                assert_eq!(b.as_slice(), expected, "pack fmt {} value {}", id, v);
                assert_eq!(unpack(b), v, "round trip fmt {} value {}", id, v);
            }
            1 => {
                let value = unpack(py_bytes::Bytes::from_slice(raw));
                let expected = i128::from_le_bytes(expected.try_into().unwrap());
                assert_eq!(value, expected, "unpack fmt {} raw {:?}", id, raw);
                assert_eq!(pack(value).as_slice(), raw);
            }
            // The public wrappers exit on errors. Compare their exact fallible
            // internals here; separate subprocess CLI tests cover exits/locations.
            2 => {
                let v = i128::from_le_bytes(raw.try_into().unwrap());
                assert_eq!(fmt.encode(v).err().unwrap().as_bytes(), expected);
            }
            3 => assert_eq!(fmt.decode(raw).err().unwrap().as_bytes(), expected),
            _ => panic!("bad test operation"),
        }
        counts[usize::from(op)] += 1;
    }
    assert!(rest.is_empty());
    assert_eq!(counts, COUNTS);
}
"""


def py_int(v):
    return v.to_bytes(16, 'little', signed=True)


def values(fmt):
    # Every signed 16-bit value. For 32-bit fields, cover full low-word and
    # high-word projections, byte transitions, sign/size boundaries, and a
    # fixed independent random sample; do not imply exhaustive 32-bit coverage.
    if fmt == "<h":
        yield from range(-32768, 32768)
    else:
        for i in range(65536):
            yield i
            yield (i << 16) | (i ^ 0xa57c)
        randoms = random.Random(280001)
        for _ in range(20000):
            yield randoms.getrandbits(32)
    for n in (0, 7, 8, 15, 16, 23, 24, 31, 32, 63, 64, 126):
        for d in (-1, 0, 1):
            yield (1 << n) + d
            yield -(1 << n) + d
    yield -(1 << 127)
    yield (1 << 127) - 1
    for v in range(-8, 0):
        yield v


def buffers(fmt):
    rng = random.Random(280002)
    if fmt == "<h":
        for i in range(65536):
            yield i.to_bytes(2, 'big')
    else:
        for i in range(65536):
            yield i.to_bytes(2, 'big') + bytes([i % 256, i // 256])
        for _ in range(35000):
            yield rng.randbytes(4)
    for size in (*range(18), 63, 64, 255, 256, 4095, 65536):
        yield rng.randbytes(size)
        yield bytes(size)


def fixtures(path):
    counts = [0] * 4
    with path.open('wb') as out:
        def record(op, fmtno, raw, expected):
            out.write(bytes([op, fmtno]))
            for value in (raw, expected):
                out.write(len(value).to_bytes(4, 'little'))
                out.write(value)
            counts[op] += 1

        def error(exc):
            return f'{type(exc).__module__}.{type(exc).__name__}: {exc}'.encode('ascii')

        for fmtno, fmt in enumerate(FORMATS):
            for value in values(fmt):
                try:
                    wire = struct.pack(fmt, value)
                except struct.error as exc:
                    record(2, fmtno, py_int(value), error(exc))
                else:
                    record(0, fmtno, py_int(value), wire)
            for raw in buffers(fmt):
                try:
                    v, = struct.unpack(fmt, raw)
                except struct.error as exc:
                    record(3, fmtno, raw, error(exc))
                else:
                    record(1, fmtno, raw, py_int(v))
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
    with tempfile.TemporaryDirectory(prefix='aor-struct-') as tmp:
        cwd = Path(tmp)
        src, rs = cwd / 'fields.py', cwd / 'fields.rs'
        program = 'import struct as wire\nfrom struct import unpack as read\n\n'
        for i, fmt in enumerate(FORMATS):
            program += (f'def pack{i}(v: int) -> bytes:\n    return wire.pack({fmt!r}, v)\n\n'
                        f'def field{i}(b: bytes) -> int:\n    return read({fmt!r}, b)[-1]\n\n')
        src.write_text(program, encoding='utf-8')
        subprocess.run([sys.executable, '-I', ROOT / 'py2rust.py', src, '-o', rs], check=True)
        generated = rs.read_text(encoding='utf-8')
        counts = fixtures(cwd / 'fixtures.bin')
        harness = HARNESS.replace('COUNTS', repr(counts))
        for name in ('pack', 'field'):
            for i in range(len(FORMATS)):
                symbol = name + str(i)
                match = re.search(r'^fn (py_f_\d+_' + symbol + r')\(', generated, re.M)
                if not match:
                    raise RuntimeError(f'missing translated function: {symbol}')
                harness = harness.replace(symbol.upper(), match[1])
        rs.write_text(generated + harness, encoding='utf-8')
        src.unlink()
        for opts in ([], ['-O']):
            exe = cwd / ('oracle.exe' if os.name == 'nt' else 'oracle')
            subprocess.run([rustc, '--edition=2021', '--test', *opts, rs, '-o', exe], cwd=cwd, check=True)
            subprocess.run([exe, '--exact', 'differential_struct'], cwd=cwd,
                           env={**os.environ, 'PATH': ''}, check=True)
    print(f'{counts[0]:,} pack and {counts[1]:,} unpack vectors (each with round trip); '
          f'{counts[2]:,} range and {counts[3]:,} length errors per build. '
          'CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
