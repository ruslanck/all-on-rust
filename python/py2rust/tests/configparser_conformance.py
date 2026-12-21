"""Offline CPython 3.12.16 differential for the restricted ConfigParser adapter.

Only synthetic literal INI is used. Compare *unmodified* Rust from the public
translator CLI in debug and optimized builds; remove Python source before runs.
"""
import argparse
import configparser
import io
import itertools
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HEADER = "from configparser import ConfigParser as Parser\n"


def make_good():
    out = io.StringIO()
    src = [HEADER]
    calls = []
    comparisons = 0

    def emit(s):
        block.append("    " + s)

    def verify(expr, value):
        nonlocal comparisons
        emit(f"print({expr})")
        print(value, file=out)
        comparisons += 1

    def read(obj, target, doc):
        verify(f"{target}.read_string({doc!r})", obj.read_string(doc))

    def get(obj, target, section, option):
        verify(f"{target}.get({section!r},{option!r})", obj.get(section, option))

    # User-visible section/option boundaries, spacing, value handling, LF vs
    # CRLF, repeated reads, defaults before AND after named sections, aliases.
    for index, (newline, sep, kspace, vs) in enumerate(itertools.product(
            ('\n', '\r\n'), ('=', ':'), ('', ' \t'), ('', '\t '))):
        calls.append(f"piece{index}()")
        block = [f"def piece{index}() -> None:"]
        parser = configparser.ConfigParser(interpolation=None)
        emit("p=Parser(interpolation=None)")
        emit("alias=p")
        verify("len(p)", len(parser)); verify("bool(p)", bool(parser))
        read(parser, 'p', '; ignored' + newline + '\t# = ignored' + newline)
        name = "S_.-" + str(index)
        values = ('', 'quoted "data"', "100% %(field)s", "red ; blue # green", "42:1=3",
                  "café", "красный", "ホーム", "du\tck", "🌈", "e\u0301", "\\x00")
        def options(values):
            return [f"kEy{i}{kspace}{sep}{vs}{v}{vs}" for i, v in enumerate(values)]
        base = [f"[{name}]", " \t# comment", "OVERRIDE:local", "empty= ", "no-BLANK: -",
                "[other]", "[DEFAULT]", "override:default", "EMPTY:inherited",
                *options(values), "[DEFAULT]", "spaces: a  b", "[default]", "separate=case matters"]
        read(parser, "alias", newline.join(base) + (newline if index % 2 else ""))
        for section in (name, "DEFAULT", "other", "default"):
            for i in range(len(values)):
                get(parser, "p", section, f"KeY{i}")
            for key in ("Empty", "override", "spaces"):
                get(parser, "alias", section, key)
        doc2 = [f"[{name}]", "override:new", "kEY0=local after", "[DEFAULT]","empty:changed", "KEY1=second"]
        read(parser, "p", newline.join(doc2))
        for section in (name, "DEFAULT", "other", "default"):
            for key in ("EMPTY", "override", "KEY0", "key1"):
                get(parser, "alias", section, key)
        verify("len(p)", len(parser))
        emit("p=Parser(interpolation=None)")
        verify("len(p)", 1); verify("len(alias)", len(parser))
        get(parser, "alias", name, "override")
        src.extend(block)
    # Byte-accurate input bound: both ASCII and multi-byte documents right on
    # the supported boundary, without printing the entire value or approximating length.
    for i, c in enumerate(("x", "я", "界", "🦆"), start=len(calls)):
        calls.append(f"piece{i}()")
        block = [f"def piece{i}() -> None:"]
        emit("p=Parser(interpolation=None)")
        parser = configparser.ConfigParser(interpolation=None)
        prefix = "[P]\nk="
        q, r = divmod(65536 - len(prefix), len(c.encode()))
        doc = prefix + c * q + "x" * r
        assert len(doc.encode()) == 65536
        read(parser, "p", doc)
        verify("len(p.get('P','K'))", len(parser.get('P', 'K')))
        src.extend(block)
    return '\n'.join(src+calls) + '\n', out.getvalue().encode('utf-8'), comparisons


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--rustc', default='rustc')
    opt = cli.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16) or not __debug__:
        cli.error('reference interpreter must be CPython 3.12.16 without -O')
    rustc = shutil.which(opt.rustc)
    if not rustc:
        cli.error('rustc required')
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    def run(argv, cwd, native=False, check=True):
        e = env | {'PATH': ''} if native else env
        p = subprocess.run(argv, cwd=cwd, env=e, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        if check and (p.returncode or p.stderr):
            raise AssertionError((p.returncode, p.stderr[-3000:]))
        return p

    with tempfile.TemporaryDirectory(prefix='aor-config-') as tmp:
        tmp = Path(tmp)
        def probe(name, source, output, error=None):
            case = tmp / name; case.mkdir()
            path = case / 'fixture.py'; rs = case / 'fixture.rs'
            path.write_text(source, encoding='utf-8')
            run([sys.executable, '-I', str(ROOT/'py2rust.py'), str(path), '-o', str(rs)], case)
            path.unlink()
            for flags in ([], ['-O']):
                exe = case / ('app.exe' if os.name == 'nt' else 'app')
                run([rustc, '--edition=2021', *flags, str(rs), '-o', str(exe)], case)
                got = run([str(exe)], case, native=True, check=error is None)
                assert got.stdout == output, (name, got.stdout[-200:])
                if error is not None:
                    assert got.returncode == 1
                    assert got.stderr.decode().strip() == f"fixture.py:5:1: runtime error: {error}", got.stderr
        source, expected, comparisons = make_good()
        probe('success', source, expected)
        failures = [
            ('[X]\na=1\n[X]', None),
            ('[DEFAULT]\nkey=1\n[DEFAULT]\nKEY=2', None),
            ('\r\n' * 100 + '[x]\r\nKey=1\r\nkEy:2', None),
            ('[A]\na=1\n[A]\na=2', None),
            ('[A]\na=1\na=2\n[A]', None),
            ('[existing]\nkey=2\n[existing]', None),
            ('', ('absent', 'MISSING')), ('', ('DEFAULT', 'MISSING')),
            ('', ('existing', 'Zz')), ('', ('default', 'existing')),
        ]
        # Errors abort the translated program, unlike catchable Python exceptions;
        # compare the exception type/message and earlier printed output, not traceback formatting.
        n = 0
        for doc, key in failures:
            parser = configparser.ConfigParser(interpolation=None)
            parser.read_string('[existing]\nkey=one')
            src = HEADER + "p=Parser(interpolation=None)\np.read_string('[existing]\\nkey=one')\nprint('before')\n"
            try:
                if key is None:
                    src += f'p.read_string({doc!r})\n'
                    parser.read_string(doc)
                else:
                    src += f'p.get({key[0]!r}, {key[1]!r})\n'
                    parser.get(*key)
            except configparser.Error as exc:
                err = type(exc).__module__ + '.' + type(exc).__name__ + ': ' + str(exc)
            else:
                raise AssertionError('reference failed to reject fixture')
            probe(f'error{n}', src, b'before\n', err)
            n += 1
        print(f'{comparisons:,} results and {n} fatal diagnostics per unmodified CLI build; CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
