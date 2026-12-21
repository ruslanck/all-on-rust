"""Offline native UTF-8/strict conformance against CPython 3.12.16; generated fixtures only."""
import argparse
import codecs
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
# This is a fixed synthetic caller, not an arbitrary input program.
PROBE = """from codecs import decode as D
def read_text(raw: bytes) -> str:
    return D(raw, 'utf-8', 'strict')
"""
# The harness supplies a native Bytes to the translated function for every
# valid case. For invalid inputs the ordinary generated function exits the
# process; test the same error-returning primitive in batch and the real fatal
# path separately (including its source location and CPython exception note).
DRIVER = r"""
fn main() {
    use std::io::{BufReader, BufWriter, Read, Write};
    let mut args = std::env::args_os().skip(1);
    let path = args.next().expect("fixtures path");
    if args.next().is_some() {
        let v = std::fs::read(path).unwrap();
        print!("{}", TRANSLATED_READ(py_bytes::Bytes::from_vec(v)));
        return;
    }
    let mut reader = BufReader::new(std::fs::File::open(path).unwrap());
    let mut out = BufWriter::new(std::io::stdout().lock());
    let mut frame = Vec::new();
    let mut header = [0; 4];
    loop {
        if reader.read(&mut header[..1]).unwrap() == 0 { break; }
        reader.read_exact(&mut header[1..]).unwrap();
        frame.resize(u32::from_le_bytes(header) as usize, 0);
        reader.read_exact(&mut frame).unwrap();
        let (tag, result) = match py_codecs::decode_strict(&frame) {
            Ok(_) => (0u8, TRANSLATED_READ(py_bytes::Bytes::from_slice(&frame))),
            Err(msg) => (1u8, msg),
        };
        out.write_all(&[tag]).unwrap();
        out.write_all(&(result.len() as u32).to_le_bytes()).unwrap();
        out.write_all(result.as_bytes()).unwrap();
    }
    out.flush().unwrap();
}
"""


def corpus():
    # Exhaustive Unicode scalars, including controls, noncharacters, BOM and
    # non-BMP planes; no surrogate code units in a scalar UTF-8 string.
    yield b''
    for code in range(0x110000):
        if not 0xd800 <= code <= 0xdfff:
            yield chr(code).encode('utf-8')
    # Every possible first and second byte, regardless of lead validity.
    for a in range(256):
        yield bytes((a,))
        for b in range(256):
            yield bytes((a, b))
    # Continuation ranges around every special UTF-8 lead classification;
    # every possible offending third/fourth byte. Test after a prefix whose
    # byte length and character count differ to catch code-point offsets.
    prefix = b'a\0\xc2\xa3'
    boundary = (0x00, 0x7f, 0x80, 0x8f, 0x90, 0x9f, 0xa0, 0xaf, 0xbf, 0xc0, 0xff)
    for lead in (0xc1, 0xc2, 0xdf, 0xe0, 0xe1, 0xec, 0xed, 0xee, 0xef, 0xf0, 0xf1, 0xf3, 0xf4, 0xf5):
        for second in boundary:
            for third in range(256):
                yield prefix + bytes((lead, second, third))
            if 0xf0 <= lead <= 0xf4:
                for third in boundary:
                    for fourth in range(256):
                        yield prefix + bytes((lead, second, third, fourth))
    # Mixed text, embedded NUL, truncated tail of every scalar width; long
    # aligned/unaligned valid prefixes before two errors: only the first wins.
    for n in (0, 1, 7, 8, 15, 16, 31, 32, 63, 64, 255, 256, 4095, 4096):
        base = b'x' * n + 'é🌍'.encode()
        for seq in ('a', '\x00', 'é', '皇', '🌍', '\ufeff', 'e\u0301', '\U0010ffff'):
            v = seq.encode()
            for end in range(len(v) + 1):
                yield base + v[:end]
                yield base + v[:end] + b'\xf5\x80'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc', default='rustc')
    args = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16) or not __debug__:
        parser.error('reference requires CPython 3.12.16 without -O')
    rustc = shutil.which(args.rustc)
    if not rustc:
        parser.error('rustc not found')
    rustc = Path(rustc).absolute()
    env = dict(os.environ, PATH='')
    with tempfile.TemporaryDirectory(prefix='aor-codecs-') as name:
        tmp = Path(name)
        run = tmp / 'empty runtime'; run.mkdir()
        src, rs = tmp / 'read.py', tmp / 'read.rs'
        src.write_text(PROBE, encoding='utf-8')
        sp.run([sys.executable, '-I', ROOT / 'py2rust.py', src, '-o', rs], check=True)
        src.unlink()  # runtime must not depend on original source
        code = rs.read_text(encoding='utf-8')
        sym = re.search(r'^fn (py_f_\d+_read_text)\(', code, flags=re.MULTILINE)
        assert sym and code.count('fn main() {') == 1
        rs.write_text(code.replace('fn main() {', 'fn original_main() {') +
                      DRIVER.replace('TRANSLATED_READ', sym[1]), encoding='utf-8')
        vectors = tmp / 'inputs.bin'; ref = tmp / 'oracle.bin'; out = tmp / 'native.bin'
        successes = errors = 0
        with vectors.open('wb') as fixtures, ref.open('wb') as oracle:
            for v in corpus():
                fixtures.write(struct.pack('<I', len(v))); fixtures.write(v)
                try:
                    result = codecs.decode(v, 'utf-8', 'strict').encode('utf-8')
                except UnicodeDecodeError as e:
                    result = f'UnicodeDecodeError: {e}'.encode('ascii')
                    tag = 1; errors += 1
                else:
                    tag = 0; successes += 1
                oracle.write(struct.pack('<BI', tag, len(result))); oracle.write(result)
        # Includes invalid lead, truncated or malformed continuation (after 1,
        # 2 and 3 verified bytes), overlongs, surrogates and out-of-range scalars.
        bad_fragments = ('80', 'c1', 'c2', 'df00', 'e08080', 'edbf', 'eda080',
                         'efbf00', 'f080', 'f490', 'f48080', 'f1808000', 'f5', 'ff')
        bads = [prefix + bytes.fromhex(h) for prefix in (b'', b'x', '☃🌍'.encode()) for h in bad_fragments]
        for extra in ([], ['-O']):
            exe = tmp / ('native.exe' if os.name == 'nt' else 'native')
            sp.run([rustc, '--edition=2021', rs, *extra, '-o', exe], cwd=tmp, check=True)
            with out.open('wb') as f:
                report = sp.run([exe, vectors], cwd=run, env=env, stdout=f, stderr=sp.PIPE, check=True)
            assert not report.stderr
            # Stream comparison keeps peak memory independent of fixture size.
            with ref.open('rb') as expected, out.open('rb') as actual:
                while True:
                    a, b = expected.read(1024 * 1024), actual.read(1024 * 1024)
                    assert a == b, 'native result differs from CPython'
                    if not a:
                        break
            for v in bads:
                try:
                    codecs.decode(v, 'utf-8', 'strict')
                except UnicodeDecodeError as e:
                    lines = [f'read.py:3:12: runtime error: UnicodeDecodeError: {e}',
                             *e.__notes__]
                else:
                    raise AssertionError(f'not an invalid vector: {v!r}')
                bad = tmp / 'bad.bin'; bad.write_bytes(v)
                r = sp.run([exe, bad, 'single'], capture_output=True, cwd=run, env=env)
                assert r.returncode != 0 and not r.stdout and r.stderr.decode().splitlines() == lines, (v, r, lines)
    print(f'{successes:,} valid and {errors:,} invalid UTF-8 vectors; {len(bads)} fatal errors with source location '
          'and exception note per build. CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
