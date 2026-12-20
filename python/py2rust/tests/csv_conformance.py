"""Offline byte-for-byte differential of the emitted default-excel CSV parser.

Reference is stock CPython 3.12.16; no imports or execution of caller inputs.
An actual CLI-produced Rust executable also runs the translated nested loops
for every successful corpus item of zero to three input strings.
"""
import argparse
import csv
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
PROGRAM = 'from csv import reader\n'
for k in range(4):
    names = list('abc'[:k])
    PROGRAM += (
        f"def encode{k}({', '.join(n + ': str' for n in names)}) -> str:\n"
        '    out = ""\n'
        f"    for row in reader([{', '.join(names)}]):\n"
        '        out = out + "R" + str(len(row)) + ":"\n'
        '        for field in row:\n'
        '            out = out + str(len(field)) + ":" + field\n'
        '    return out\n'
    )

HARNESS = r"""
#[test]
fn csv_vectors() {
    fn u32_field(bytes: &mut &[u8]) -> usize {
        let (part, rest) = bytes.split_at(4); *bytes = rest;
        u32::from_le_bytes(part.try_into().unwrap()) as usize
    }
    fn text(bytes: &mut &[u8]) -> String {
        let len = u32_field(bytes); let (part, rest) = bytes.split_at(len); *bytes = rest;
        std::str::from_utf8(part).unwrap().to_owned()
    }
    let file = std::fs::read("fixtures.bin").unwrap();
    let mut bytes = &file[..];
    for id in 0..COUNT {
        let k = u32_field(&mut bytes);
        let lines: Vec<_> = (0..k).map(|_| text(&mut bytes)).collect();
        let mut reader = py_csv::Reader::new(lines.clone(), (1, 1));
        let mut want = String::new();
        let count = u32_field(&mut bytes);
        for r in 0..count {
            let n = u32_field(&mut bytes);
            let row = reader.try_row().unwrap().expect("missing row");
            assert_eq!(row.len(), n as i128, "input {id}, row {r}");
            want.push_str(&format!("R{n}:"));
            for cell in row.cells() {
                let oracle = text(&mut bytes);
                assert_eq!(cell, oracle, "input {id}, row {r}");
                want.push_str(&format!("{}:", oracle.chars().count()));
                want.push_str(&oracle);
            }
        }
        let error = text(&mut bytes);
        if error.is_empty() {
            assert!(reader.try_row().unwrap().is_none(), "input {id}: extra row");
            let rendered = match lines.as_slice() {
                [] => ENCODE0(),
                [a] => ENCODE1(a.clone()),
                [a,b] => ENCODE2(a.clone(),b.clone()),
                [a,b,c] => ENCODE3(a.clone(),b.clone(),c.clone()),
                _ => continue,
            };
            assert_eq!(rendered, want, "translated loops, input {id}");
        } else {
            assert_eq!(reader.try_row().err(), Some(error.as_str()), "diagnostic, input {id}");
        }
    }
    assert!(bytes.is_empty());
}
"""


def vectors():
    yield []
    # Exhaust every token string and every split into two physical lines,
    # including empty chunks at the ends. CR/LF are data, not split markers.
    for n in range(7):
        for letters in product('a,"\r\n', repeat=n):
            s = ''.join(letters)
            yield [s]
            for i in range(len(s) + 1):
                yield [s[:i], s[i:]]
    rng = random.Random(250025)
    alphabet = 'ab,"\r\n\\\x00éᄀ中🦆\u2028\ufdd0'
    for _ in range(7000):
        yield [''.join(rng.choices(alphabet, k=rng.randrange(16))) for _ in range(rng.randrange(1, 8))]
    for char in ('x', '🦆'):
        for size in (131071, 131072, 131073):
            for fields in ([char * size + ',x'], ['pre,"' + char * (size - 1), char + '",end'],
                           [char * size + ',' + char * size], ['a','b','"' + char * size]):
                yield fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16):
        parser.error('reference requires CPython 3.12.16')
    if csv.field_size_limit() != 131072:
        parser.error('reference requires the default field size limit')
    compiler = shutil.which(args.rustc)
    if compiler is None:
        parser.error('rustc not found')
    rustc = Path(compiler).resolve()
    with tempfile.TemporaryDirectory(prefix='aor-csv-') as tmp:
        cwd = Path(tmp)
        source, rust = cwd / 'parser.py', cwd / 'parser.rs'
        source.write_text(PROGRAM, encoding='utf-8')
        subprocess.run([sys.executable, '-I', ROOT / 'py2rust.py', source, '-o', rust], check=True)
        generated = rust.read_text(encoding='utf-8')
        harness = HARNESS
        for k in range(4):
            symbol = re.search(r'^fn (py_f_\d+_encode' + str(k) + r')\(', generated, re.M)
            if symbol is None:
                raise RuntimeError(f'missing actual translated function encode{k}')
            harness = harness.replace(f'ENCODE{k}', symbol[1])
        count = valid = errors = loops = 0
        with (cwd / 'fixtures.bin').open('wb') as f:
            def u32(n):
                f.write(struct.pack('<I', n))

            def text(s):
                raw = s.encode('utf-8')
                u32(len(raw))
                f.write(raw)

            for lines in vectors():
                rows, error = [], ''
                try:
                    rows.extend(csv.reader(lines))
                except csv.Error as exc:
                    error = f'{type(exc).__module__}.{type(exc).__name__}: {exc}'
                u32(len(lines))
                for line in lines:
                    text(line)
                u32(len(rows))
                for row in rows:
                    u32(len(row))
                    for field in row:
                        text(field)
                text(error)
                count += 1
                valid += not error
                errors += bool(error)
                loops += not error and len(lines) <= 3
        rust.write_text(generated + harness.replace('COUNT', str(count)), encoding='utf-8')
        source.unlink()
        for flags in ([], ['-O']):
            exe = cwd / ('oracle.exe' if os.name == 'nt' else 'oracle')
            subprocess.run([rustc, '--edition=2021', '--test', *flags, rust, '-o', exe], cwd=cwd, check=True)
            subprocess.run([exe, '--exact', 'csv_vectors'], cwd=cwd, env={**os.environ, 'PATH':''}, check=True)
    print(f'{count:,} input sequences per build: {valid:,} successes, {errors:,} errors with checked prefix; '
          f'{loops:,} actual translated nested loops; CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
