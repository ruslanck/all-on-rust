"""Offline differential test of the actual CLI and its unmodified standalone Rust output."""
import argparse
import fnmatch
import itertools
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def patterns():
    terms = ('a', 'é', '*', '?', '[a-c]', '[A-z]', '/')
    pats = {''.join(s) for n in range(4) for s in itertools.product(terms, repeat=n)}
    pats.update(chr(i) for i in range(128) if chr(i) != '[')
    pats.update(('a*a*b*ab?', '[a-aa-a]?', '[0-9A-C_ ]', '[ -_]', '[a-aZ-Z]',
                 ']', ']*\\?', '*.[a-c]', '**/.*',
                 'а?🦆*', '*世界', '👩\u200d🔬', 'e\u0301?', '\x00*\n',
                 '\U0010ffff*', '\u007f', '*?*?***', '*a*a*a*b'))
    return sorted(pats)


def subjects():
    texts = {''.join(s) for n in range(5) for s in itertools.product('ab/é\n', repeat=n)}
    texts.update(chr(i) for i in range(128))
    texts.update(('.name', 'a/b.txt', '.a/.b', ']', 'A', '_', '7', ' ', '\u007f',
                  '🙂', '\U0010ffff', '世界', 'αa', 'e\u0301', 'а\n🦆', '👩\u200d🔬',
                  '🇲🇳', 'Zz', '\x00\n', 'x\\y', 'ababab', 'ab' * 13, 'a' * 37 + 'b'))
    return sorted(texts)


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
    # Compile each literal just once. Each group prints booleans in input order.
    chunks = [pats[i:i + 16] for i in range(0, len(pats), 16)]
    src = ['from fnmatch import fnmatchcase as f']
    for i, group in enumerate(chunks):
        calls = ', '.join(f'f(s, {p!r})' for p in group)
        src.extend((f'def group{i}(s: str) -> None:', f'    print({calls})'))
    src.append('def probe(s: str) -> None:')
    src.extend(f'    group{i}(s)' for i in range(len(chunks)))
    src.extend(f'probe({name!r})' for name in texts)
    extra = [('a' * 700 + 'b', '*a' * 511 + '*b'), ('a' * 700, '*a' * 511 + '*b'),
             ('', '*' * 1024), ('🙂' * 1024, '?' * 1024), ('🙂' * 1023, '?' * 1024),
             ('🦆' * 1024, '🦆' * 1024), ('', ''), ('x', '')]
    src.extend(f'print(f({n!r}, {p!r}))' for n, p in extra)
    ref = bytes(fnmatch.fnmatchcase(name, pattern) for name in texts for pattern in pats)
    ref += bytes(fnmatch.fnmatchcase(n, p) for n, p in extra)
    with tempfile.TemporaryDirectory(prefix='aor-fnmatch-') as name:
        d = Path(name)
        prog, rust = d/'fixture.py', d/'fixture.rs'
        empty = d/'empty'
        empty.mkdir()
        prog.write_text('\n'.join(src) + '\n', encoding='utf-8')
        subprocess.run([sys.executable, '-I', ROOT/'py2rust.py', prog, '-o', rust], check=True)
        prog.unlink()
        for flags in ([], ['-O']):
            exe = d/('probe.exe' if os.name == 'nt' else 'probe')
            subprocess.run([rustc, '--edition=2021', *flags, rust, '-o', exe], check=True)
            out = subprocess.run([exe], cwd=empty, env=dict(os.environ, PATH=''),
                                 stdout=subprocess.PIPE, check=True, timeout=180).stdout.split()
            assert len(out) == len(ref), (len(out), len(ref))
            for j, (actual, expected) in enumerate(zip(out, ref)):
                if actual != (b'True' if expected else b'False'):
                    t, p = divmod(j, len(pats))
                    case = (texts[t], pats[p]) if t < len(texts) else extra[j-len(pats)*len(texts)]
                    raise AssertionError((case, actual, bool(expected)))
    print(f'{len(pats):,} literal patterns × {len(texts):,} names + {len(extra)} boundaries = '
          f'{len(ref):,} predicate results per unmodified CLI build; CPython 3.12.16 matched, '
          'debug and optimized.')


if __name__ == '__main__':
    main()
