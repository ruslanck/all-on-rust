"""Offline shlex differential, invoking only the translator and its unmodified Rust output."""
import argparse
import csv
import io
import itertools
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def good():
    # Keep only successful inputs for the one-process print corpus; fatal
    # lexical errors get separate executable tests below, not silent skipping.
    for n in range(6):
        for letters in itertools.product("a'\x22\\ #\t", repeat=n):
            s = ''.join(letters)
            try:
                tokens = shlex.split(s)
            except ValueError:
                continue
            yield s, repr(tokens)
    # Exercise every transition of CPython's printable table and its two
    # neighbors; placing the character in a quoted field preserves whitespace.
    prior = False
    probes = {0, 0x7f, 0xff, 0x100, 0xffff, 0x10000, 0x10ffff}
    for v in range(0x110000):
        val = chr(v).isprintable()
        if val != prior:
            probes.update((v - 1, v, v + 1))
            prior = val
    for v in sorted(probes):
        if 0 <= v < 0x110000 and not 0xd800 <= v <= 0xdfff:
            c = chr(v)
            s = '"' + c.replace('\\', '\\\\').replace('"', '\\"') + '"'
            yield s, repr(shlex.split(s))
    for s in ["'первая строка\nвторая' конец", "𑁍é🌈\u200d🦆", "a\x0bb\x0cc\u0085d\u2028e",
              "one \"a\\\nb\" 'x\\y'", "'x\r\ny'\nyes", "\\x" * 2048,
              "'a\\b' \"c\\zd\"", "a''\"\"b'c d'"]:
        yield s, repr(shlex.split(s))


def physical_records(texts):
    # Quote all fields (also lone CR/LF). Each chunk is one physical argument
    # to the existing native CSV adapter, not an external input file.
    out = []
    for i in range(0, len(texts), 180):
        s = io.StringIO(newline='')
        csv.writer(s, quoting=csv.QUOTE_ALL, lineterminator='\r\n').writerow(texts[i:i+180])
        out.append(s.getvalue())
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rustc', default='rustc')
    opt = parser.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16) or not __debug__:
        parser.error('reference interpreter must be CPython 3.12.16 without -O')
    rustc = shutil.which(opt.rustc)
    if not rustc:
        parser.error('supply --rustc')
    data = list(good())
    records = physical_records([s for s, _ in data])
    src = ('from shlex import split as words\nfrom csv import reader\n'
           + f'for row in reader({records!r}):\n    for text in row:\n        print(words(text))\n')
    expected = ''.join(r + '\n' for _, r in data).encode()
    bad = ("red 'blue", 'red "blue', "'x\\", 'word\\', '"word\\')
    with tempfile.TemporaryDirectory(prefix='aor-shlex-') as name:
        d = Path(name)
        empty = d/'empty'
        empty.mkdir()
        for i, text in enumerate((None,) + bad):
            if text is None:
                source, message = src, None
            else:
                source = f'from shlex import split\nprint(split({text!r}))\n'
                try:
                    shlex.split(text)
                except ValueError as exc:
                    message = f'ValueError: {exc}'.encode()
                else:
                    raise AssertionError('bad fixture did not fail')
            pyfile, rsfile = d/f'fixture{i}.py', d/f'fixture{i}.rs'
            pyfile.write_text(source, encoding='utf-8')
            subprocess.run([sys.executable, '-I', ROOT/'py2rust.py', pyfile, '-o', rsfile], check=True)
            pyfile.unlink()
            for flags in ([], ['-O']):
                exe = d/('probe.exe' if os.name == 'nt' else 'probe')
                subprocess.run([rustc, '--edition=2021', *flags, rsfile, '-o', exe], check=True)
                p = subprocess.run([exe], cwd=empty, env=dict(os.environ, PATH=''), capture_output=True, timeout=90)
                if message is None:
                    assert p.returncode == 0 and not p.stderr and p.stdout == expected, (i, p.stderr, len(p.stdout))
                else:
                    assert p.returncode != 0 and not p.stdout and p.stderr.rstrip().endswith(message), (i, p.stderr)
    print(f'{len(data):,} token lists and {len(bad)} fatal errors per unmodified CLI build; '
          'CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
