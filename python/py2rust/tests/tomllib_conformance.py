"""Compare the CLI's unmodified native TOML output with CPython 3.12.16 on synthetic literals."""
import argparse
import io
import itertools
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
HEADER = "import tomllib as t\nfrom tomllib import loads as parse\n"


def success():
    """Generate bounded native operations and independent tomllib outputs."""
    roots = [HEADER]
    invocations = []
    output = io.StringIO()
    observations = 0

    def begin():
        name = f"scenario_{len(invocations)}"
        roots.append(f"def {name}() -> None:")
        invocations.append(name + "()")

    def emit(line):
        roots.append("    " + line)

    def verify(expr, result):
        nonlocal observations
        emit(f"print({expr})")
        print(result, file=output)
        observations += 1

    scalars = (
        "true", "false", "0", "+0", "-0", "1_2_345", "+123", "-7_770",
        "170141183460469231731687303715884105727", "-170141183460469231731687303715884105728",
        '""', "''", '\'text # comment? = [] "\'', r'"space \b\t\n\f\r\"\\end"',
        r'"codepoints \u0000\u0085\uE000\U0001F986\U0010FfFf"',
        '"роса \t café e\u0301 a\u0085\u2028\u2029\u200b\ue000\ufdd0\U0010ffff 𑁍🦆"',
        r'"\\uD800"', "'\\n\\uD800 \\ literal'", r'"\u007F\u000a\u000d\u0022\u005c"',
    )
    for n, (nl, pre, pad, suffix) in enumerate(itertools.product(
            ('\n', '\r\n'), ('', ' \t'), ('', '\t '), ('', '# x=2 🦆 \t\u2029'))):
        begin()
        lines = [
            pre + '# cfg comment \u0085\U000F0000',
            pre + f'Root{pad}={pad}"root-{n}"{pad}{suffix}',
            pre + f'[{pad}on-{pad}]{pad}{suffix}',
            *(pre + f'K{i}_{pad}={pad}{value}{pad}{suffix}' for i, value in enumerate(scalars)),
            pre + f'[{pad}On-{pad}]{pad}{suffix}',
            pre + f'[{pad}123{pad}]{pad}{suffix}',
            pre + f'Root{pad}={pad}+8{pad}{suffix}',
            pre + f'{pad}{suffix}',
        ]
        doc = nl.join(lines) + (nl if n % 2 else '')
        result = tomllib.loads(doc)
        emit(f"x=t.loads({doc!r})")
        emit("alias=x")
        emit("sub=alias['on-']")
        for key in ('on-', 'On-', '123'):
            verify(f"len(x[{key!r}])", len(result[key]))
            verify(f"bool(x[{key!r}])", bool(result[key]))
        verify("len(x)", len(result))
        verify("alias['Root']", result['Root'])
        verify("x['123']['Root']", result['123']['Root'])
        for i in range(len(scalars)):
            key = f'K{i}_'
            verify(f"sub[{key!r}]", result['on-'][key])
        # Every key and type is unchanged after source-order permutation.
        reordered = nl.join(lines[:2] + [
            lines[-3], lines[-2], lines[-4], lines[2],
            *reversed(lines[3:-4]),
        ])
        result2 = tomllib.loads(reordered)
        assert result2 == result
        emit(f"x=parse({reordered!r})")
        verify("x['on-']['K8_']", result['on-']['K8_'])
        verify("sub['K5_']", result['on-']['K5_'])
        verify("len(alias)", len(result))

    for filler in ("t", "я", "界", "🦆"):
        # The exact boundary is bytes, not Unicode scalar count.
        prefix = "[doc]\nlong='"
        quotient, tail = divmod(65536 - len(prefix) - 1, len(filler.encode()))
        doc = prefix + filler * quotient + "t" * tail + "'"
        assert len(doc.encode()) == 65536
        begin()
        emit(f"x = parse({doc!r})")
        verify("len(x['doc']['long'])", len(tomllib.loads(doc)['doc']['long']))
    # Keep one large basic block, not one function per access. A small
    # source with 192 chained lookups reproduces the default-stack Rust 1.96
    # optimized-build failure if each call inlines BTreeMap traversal.
    begin()
    for i in range(192):
        doc = f'[example]\nlabel="row {i}"\n'
        emit(f"x = parse({doc!r})")
        verify("x['example']['label']", tomllib.loads(doc)['example']['label'])
    return '\n'.join(roots + invocations) + '\n', output.getvalue().encode('utf-8'), observations


def errors():
    for tail in ('', '\n', '\r\n', ' \t', '# 🎨', ' \t# comment\r\n'):
        yield "d = 1\r\n d  = '🦆'" + tail
        yield "[options]\r\n[ \toptions ]" + tail
    yield "name = 'alpha'\n[ name ]"
    yield "[table]\nkey=true\nkey='\u0085é'\n[table]"
    yield "[A]\na=1\na=\"\\U0001F986\"\r\n"
    yield "duplicate=1\nduplicate=2\n" + "[other]\nexact=3"
    yield "\r\n" * 100 + "a=\"\u2029\"\r\na='é' # final"
    yield "A=1\n[A] # uppercase table vs scalar"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--rustc', default='rustc')
    opt = cli.parse_args()
    if sys.implementation.name != 'cpython' or sys.version_info[:3] != (3, 12, 16) or not __debug__:
        cli.error('reference interpreter must be CPython 3.12.16 without -O')
    rustc = shutil.which(opt.rustc)
    if not rustc:
        cli.error('rustc required')
    env = os.environ | {'PYTHONDONTWRITEBYTECODE': '1'}

    def invoke(args, cwd, native=False, check=True):
        proc = subprocess.run(args, cwd=cwd, env=env | ({'PATH': ''} if native else {}),
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
        if check:
            assert proc.returncode == 0 and not proc.stderr, (proc.returncode, proc.stderr[-2500:])
        return proc

    with tempfile.TemporaryDirectory(prefix='aor-tomllib-') as temp:
        temp = Path(temp)
        def probe(name, source, expected, error=None):
            folder = temp / name
            folder.mkdir()
            path, rust = folder / 'synthetic.py', folder / 'generated.rs'
            path.write_text(source, encoding='utf-8')
            invoke([sys.executable, '-I', str(ROOT/'py2rust.py'), str(path), '-o', str(rust)], folder)
            path.unlink()
            isolated = folder / 'isolated'
            isolated.mkdir()
            for flags in ([], ['-O']):
                binary = folder / ('app.exe' if os.name == 'nt' else 'app')
                invoke([rustc, '--edition=2021', *flags, str(rust), '-o', str(binary)], folder)
                got = invoke([str(binary)], isolated, native=True, check=(error is None))
                assert got.stdout == expected, (name, flags, got.stdout[-200:])
                if error is not None:
                    assert got.returncode == 1, (name, flags, got.returncode)
                    assert got.stderr.decode().strip() == (
                        f"synthetic.py:4:1: runtime error: {error}"
                    ), (name, flags, got.stderr)
        source, expected, observations = success()
        probe('success', source, expected)
        count = 0
        for i, doc in enumerate(errors()):
            try:
                tomllib.loads(doc)
            except tomllib.TOMLDecodeError as exc:
                diagnostic = f"{type(exc).__module__}.{type(exc).__name__}: {exc}"
            else:
                raise AssertionError('reference unexpectedly accepted a conflict')
            probe(f'error{i:02d}', HEADER + f"print('before error')\nparse({doc!r})\n",
                  b'before error\n', diagnostic)
            count += 1
        print(f'{observations:,} results and {count} fatal diagnostics per unmodified CLI build; CPython 3.12.16 matched, debug and optimized.')


if __name__ == '__main__':
    main()
