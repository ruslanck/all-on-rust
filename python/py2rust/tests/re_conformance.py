"""Offline cross-check of the supported re.fullmatch predicate; only our synthetic fixtures."""
import argparse
import itertools
from pathlib import Path
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def patterns():
    terms = [a + q for a in ('a', 'b', '[ab]', '[0-9]', '[A-Za-z0-9_ ]')
             for q in ('', '?', '*', '+')]
    values = {''.join(s) for n in range(3) for s in itertools.product(terms, repeat=n)}
    values.update(chr(i) for i in range(128) if chr(i) not in r'.^$*+?{}[]\|()')
    values.update(('a*a?a+bb?', 'a?ab*b', '[a-c]*b+c?', '[A-z]', '[ -A]', '[ a-z0-9_]',
                   '[A-Z][a-z]+ [A-Z][a-z]+', '[a-aa-a]?', '\n+\x00?\x7f*'))
    return sorted(values)


def subjects():
    result = {''.join(v) for n in range(5) for v in itertools.product('ab0Z', repeat=n)}
    result.update(chr(i) for i in range(128))
    result.update(('ab7', 'ab!b', '_', 'Tom Clark', 'A B', 'Zz Zz', 'ß', 'é', 'e\u0301',
                   'Привет', '😀', 'aб', 'αa', '\n\x00\x7f', 'aaabbb', 'a' * 40, 'b' * 40))
    return sorted(result)


RUNNER = r'''
fn main() {
    use std::io::{BufWriter, Write, Read};
    let funcs: &[fn(String) -> bool] = &[FUNCTION_TABLE];
    let mut corpus = Vec::new();
    std::io::stdin().read_to_end(&mut corpus).unwrap();
    let mut data = corpus.as_slice();
    let mut out = BufWriter::new(std::io::stdout().lock());
    while !data.is_empty() {
        let n = u32::from_le_bytes(data[..4].try_into().unwrap()) as usize;
        let s = std::str::from_utf8(&data[4..4+n]).unwrap();
        for f in funcs {
            out.write_all(&[u8::from(f(s.to_owned()))]).unwrap();
        }
        data = &data[4+n..];
    }
    out.flush().unwrap();
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc', default='rustc')
    opt = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16):
        parser.error('reference interpreter must be CPython 3.12.16')
    if not __debug__:
        parser.error('run without Python -O')
    rustc = shutil.which(opt.rustc)
    if not rustc:
        parser.error('supply --rustc')
    pats, texts = patterns(), subjects()
    compiled = [re.compile(p) for p in pats]
    reference = bytes(m.fullmatch(s) is not None for s in texts for m in compiled)
    data = b''.join(struct.pack('<I', len(b)) + b for b in (s.encode() for s in texts))
    with tempfile.TemporaryDirectory(prefix='aor-re-') as name:
        d = Path(name)
        src, rs = d/'probe.py', d/'probe.rs'
        defs = ''.join(f'def case{i}(s: str) -> bool:\n    return f({p!r}, s) is not None\n'
                       for i, p in enumerate(pats))
        src.write_text("from re import fullmatch as f\n" + defs +
                       "print(bool(f('[A-Z]+[0-9]?', 'AB7')), f('a?', '') is None)\n",
                       encoding='utf-8')
        subprocess.run([sys.executable, '-I', ROOT/'py2rust.py', src, '-o', rs], check=True)
        code = rs.read_text(encoding='utf-8')
        syms = re.findall(r'^fn (py_f_\d+_case(\d+))\(', code, re.M)
        assert [int(i) for _, i in syms] == list(range(len(pats)))
        assert code.count('fn main() {') == 1
        instrumented = d/'batch.rs'
        instrumented.write_text(code.replace('fn main() {', 'fn orig_main() {') +
                                RUNNER.replace('FUNCTION_TABLE', ','.join(n for n, _ in syms)),
                                encoding='utf-8')
        runtime_environment = dict(os.environ, PATH='')
        for mode in ([], ['-O']):
            binary = d/('probe.exe' if os.name == 'nt' else 'probe')
            def build(source):
                subprocess.run([rustc, '--edition=2021', *mode, source, '-o', binary], check=True)
            def run(inp):
                return subprocess.run([binary], cwd=d, input=inp, env=runtime_environment,
                                      stdout=subprocess.PIPE, check=True, timeout=90).stdout
            build(rs)  # exercise the real CLI output before replacing its entry point for bulk tests
            assert run(b'').splitlines() == [b'True False']
            build(instrumented)
            actual = run(data)
            assert len(actual) == len(reference), (len(actual), len(reference))
            for j, (a, b) in enumerate(zip(actual, reference)):
                if a != b:
                    ti, pi = divmod(j, len(pats))
                    raise AssertionError((pats[pi], texts[ti], bool(a), bool(b)))
    print(f'{len(pats):,} literal patterns × {len(texts):,} texts = {len(reference):,} predicate results '
          'per build; CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
