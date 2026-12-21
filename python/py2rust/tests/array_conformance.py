"""Offline array('B') differential against CPython 3.12.16; deterministic, trusted fixtures."""
import argparse
from array import array
import ctypes
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
# Exercise every ordered pair of bytes through the real converter, not just a
# Rust helper. The first alias is rebound and snapshots are printed *after*
# every mutation, so a copy-on-assignment or mutable byte view fails the test.
PAIRS = """from array import array as Buffer
import array as buffers
for first in range(256):
    for second in range(256):
        a = b = Buffer('B')
        old = a.tobytes()
        a.append(first)
        partial = b.tobytes()
        b.append(second)
        same = b
        b = buffers.array('B')
        b.append((first + second) % 256)
        print(old, partial, a.tobytes(), same.tobytes(), b.tobytes(), len(a), len(b), bool(a), not b)
"""
# This separate translated function takes an i128. Only the test entry point
# reads the integer from argv, so the checked range failures use exactly the
# same generated function as a normal Python caller, without recompiling it
# for each (fatal) error. Inputs are generated in this file, not read from users.
ONE = """from array import array as A

def probe(v: int) -> bytes:
    a = A('B')
    a.append(v)
    return a.tobytes()
"""


def bounds():
    bits = ctypes.sizeof(ctypes.c_long) * 8
    fixed = {-(1 << 127), (1 << 127) - 1}
    for boundary in (-(1 << (bits - 1)), (1 << (bits - 1)) - 1, -32768, 0, 127, 255, 256, 32767):
        fixed.update(range(boundary - 3, boundary + 4))
    for e in range(8, 127):
        fixed.add(1 << e)
        fixed.add(-(1 << e))
    return sorted(fixed | set(range(-4, 261)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc', default='rustc')
    args = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16):
        parser.error('reference requires CPython 3.12.16')
    if not __debug__:
        parser.error('run without Python -O')
    found = shutil.which(args.rustc)
    if not found:
        parser.error('rustc not found')
    rustc = Path(found).absolute()
    with tempfile.TemporaryDirectory(prefix='aor-array-') as tmp:
        root = Path(tmp)
        run = root / 'empty working directory'
        run.mkdir()
        env = dict(os.environ, PATH='')
        probe_rs = root / 'one.rs'
        pair_rs = root / 'pairs.rs'
        pair_py = root / 'pairs.py'
        one_py = root / 'one.py'
        pair_py.write_text(PAIRS, encoding='utf-8')
        one_py.write_text(ONE, encoding='utf-8')
        # Force LF in the oracle output on Windows as well as Linux.
        expected = sp.check_output([sys.executable, '-I', '-c',
                                    "import runpy, sys; sys.stdout.reconfigure(newline='\\n'); runpy.run_path(sys.argv[1])",
                                    pair_py], cwd=root)
        assert expected.count(b'\n') == 256 * 256
        for src, dst in ((pair_py, pair_rs), (one_py, probe_rs)):
            sp.run([sys.executable, '-I', ROOT / 'py2rust.py', src, '-o', dst], check=True)
            src.unlink()
        generated = probe_rs.read_text(encoding='utf-8')
        symbol = re.search(r'^fn (py_f_\d+_probe)\(', generated, flags=re.MULTILINE)
        if not symbol or generated.count('fn main() {') != 1:
            raise AssertionError('missing translated probe or main')
        entry = r'''
fn main() {
    let n: i128 = std::env::args().nth(1).unwrap().parse().unwrap();
    let b = PROBE(n);
    print!("{}", b.at(0, (1, 1)));
}
'''.replace('PROBE', symbol[1])
        probe_rs.write_text(generated.replace('fn main() {', 'fn original_main() {') + entry, encoding='utf-8')
        values = bounds()
        outcomes = []
        for n in values:
            a = array('B')
            try:
                a.append(n)
            except OverflowError as e:
                outcomes.append((None, f'OverflowError: {e}'.encode('ascii')))
            else:
                outcomes.append((str(a.tobytes()[0]).encode('ascii'), None))
        successes = sum(1 for _, error in outcomes if error is None)
        assert successes == 256
        for extra in ([], ['-O']):
            for source, name in ((pair_rs, 'pairs'), (probe_rs, 'probe')):
                exe = root / (name + ('.exe' if os.name == 'nt' else ''))
                sp.run([rustc, '--edition=2021', source, *extra, '-o', exe], cwd=root, check=True)
                if name == 'pairs':
                    result = sp.run([exe], cwd=run, env=env, capture_output=True, check=True)
                    assert not result.stderr and result.stdout == expected, 'array order, alias or snapshot differs'
                    continue
                for n, (out, error) in zip(values, outcomes):
                    result = sp.run([exe, str(n)], cwd=run, env=env, capture_output=True)
                    if error is None:
                        assert result.returncode == 0 and result.stdout == out and not result.stderr, n
                    else:
                        assert result.returncode != 0 and not result.stdout, n
                        assert result.stderr.splitlines() == [b'one.py:5:5: runtime error: ' + error], (n, result.stderr, error)
    print(f'65,536 ordered pairs with aliases/snapshots; {successes} valid single bytes and {len(values)-successes} '
          'exact boundary errors per build. CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
