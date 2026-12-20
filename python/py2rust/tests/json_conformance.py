"""Offline byte-for-byte differential for CPython 3.12.16 json.dumps of scalar strings.

All valid single Unicode scalars and a deterministic mixed-string corpus are
passed to functions emitted through the real converter CLI. The Rust executables
run with no Python on PATH. The length-prefixed fixture contains data, not code.
"""
import argparse
import json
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
PROGRAM = """import json as j
from json import dumps as encode

def ascii_text(s: str) -> str:
    return j.dumps(s)

def raw_text(s: str) -> str:
    return encode(s, ensure_ascii=False)
"""
HARNESS = r"""
#[test]
fn json_vectors() {
    fn field<'a>(input: &mut &'a [u8]) -> &'a [u8] {
        let (n, remaining) = input.split_at(4);
        let len = u32::from_le_bytes(n.try_into().unwrap()) as usize;
        let (value, rest) = remaining.split_at(len);
        *input = rest;
        value
    }
    let bytes = std::fs::read("fixtures.bin").unwrap();
    let mut pending = &bytes[..];
    for i in 0..COUNT {
        let s = std::str::from_utf8(field(&mut pending)).unwrap();
        assert_eq!(ASCII_TEXT(s.to_owned()).as_bytes(), field(&mut pending),
                   "default ensure_ascii, vector {i}");
        assert_eq!(RAW_TEXT(s.to_owned()).as_bytes(), field(&mut pending),
                   "ensure_ascii=False, vector {i}");
    }
    assert!(pending.is_empty(), "unconsumed reference bytes");
}
"""


def vectors():
    for cp in range(0x110000):
        if not 0xd800 <= cp <= 0xdfff:
            yield chr(cp)
    alphabet = [chr(c) for c in range(0, 0x100)] + list(
        '世界яéß𐀀😀\U0010ffff\u0301\u2028\u2029\u200d\ue000\ufdd0\ufeff\ufffe\uffff')
    yield ''
    yield ''.join(alphabet)
    yield ''.join(reversed(alphabet))
    yield '\\"\x00😀' * 10000
    rng = random.Random(0xA024)
    for _ in range(1024):
        yield ''.join(rng.choices(alphabet, k=rng.randrange(0, 151)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 16):
        parser.error("this reference test requires CPython 3.12.16")
    compiler = shutil.which(args.rustc)
    if compiler is None:
        parser.error("rustc not found")
    rustc = Path(compiler).resolve()
    with tempfile.TemporaryDirectory(prefix="aor-json-") as tmp:
        work = Path(tmp)
        source, rust = work / 'encode.py', work / 'encode.rs'
        source.write_text(PROGRAM, encoding='utf-8')
        subprocess.run([sys.executable, "-I", ROOT / 'py2rust.py', source, '-o', rust], check=True)
        generated = rust.read_text(encoding='utf-8')
        harness = HARNESS
        for name in ('ascii_text', 'raw_text'):
            match = re.search(r'^fn (py_f_\d+_' + name + r')\(', generated, re.M)
            if match is None:
                raise RuntimeError(f"translated {name}() symbol not found")
            harness = harness.replace(name.upper(), match[1])

        count = 0
        with (work / 'fixtures.bin').open('wb') as fixture:
            for text in vectors():
                for v in (text, json.dumps(text), json.dumps(text, ensure_ascii=False)):
                    b = v.encode('utf-8')
                    fixture.write(struct.pack('<I', len(b)))
                    fixture.write(b)
                count += 1
        if count != 1_112_064 + 1028:
            raise RuntimeError(f"unexpected vector count: {count}")
        rust.write_text(generated + harness.replace('COUNT', str(count)), encoding='utf-8')
        source.unlink()
        for flags in ([], ['-O']):
            exe = work / ('test.exe' if os.name == 'nt' else 'test')
            subprocess.run([rustc, '--edition=2021', '--test', *flags, rust, '-o', exe], cwd=work, check=True)
            subprocess.run([exe, '--exact', 'json_vectors'], cwd=work, env=dict(os.environ, PATH=''), check=True)
    print(f"{count:,} input strings ({count * 2:,} encoded outputs per build): "
          "CPython 3.12.16 matched byte-for-byte, debug and optimized")


if __name__ == '__main__':
    main()
