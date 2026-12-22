"""Compare unmodified Py2Rust CLI output for html.escape with CPython 3.12.16."""

import argparse
import html
from itertools import product
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    yield ""
    alphabet = ('&', '<', '>', '"', "'", '&amp;', '&#x27;', '&quot;', '&#62;',
                'a', 'é', '茶', '🌱', '\0', '\t', '\r\n', '\u0301')
    for pair in product(alphabet, repeat=2):
        yield "".join(pair)
    for item in alphabet:
        yield item * 37
    bounds = (0, 0x7f, 0x80, 0x7ff, 0x800, 0xfffd, 0x10000, 0x10ffff)
    for codepoint in (*bounds, *range(256), 0x2028, 0x2029, 0x200d, 0xfeff):
        yield '<&' + chr(codepoint) + "'>"
    rng = random.Random(4809)
    for width in range(1, 23):
        for _ in range(17):
            yield "".join(rng.choices(alphabet, k=width))
    yield "".join(alphabet) * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    options = parser.parse_args()
    if sys.version_info[:3] != (3, 12, 16):
        parser.error("use the pinned reference CPython 3.12.16")
    if not (rustc := shutil.which(options.rustc)):
        parser.error("rustc not found")
    rustc = Path(rustc).resolve()
    converter = options.converter.resolve()
    env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "PYTHONOPTIMIZE"):
        env.pop(name, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    # One call expression per source per spelling; the expected result is
    # generated independently using the pinned CPython function, not a local
    # map of expected escapes. Literal CR, LF and NUL reach stdout unchanged.
    cases = list(fixtures())
    code = ["import html as markup", "from html import escape as esc"]
    calls = []
    expected = bytearray()
    forms = ("esc({})", "markup.escape({}, True)", "esc({}, quote=True)",
             "markup.escape({}, False)", "esc({}, quote=False)")
    for mode, form in enumerate(forms):
        for value in cases:
            calls.append("    print(" + form.format(repr(value)) + ")")
            expected.extend(html.escape(value, mode < 3).encode("utf-8") + b"\n")
    blocks = []
    for offset in range(0, len(calls), 96):
        name = f"fixture_{offset}"
        code.extend([f"def {name}() -> None:", *calls[offset:offset+96]])
        blocks.append(name + "()")
    code.extend(blocks)

    with tempfile.TemporaryDirectory(prefix="aor-html-conf-") as temp:
        path = Path(temp)
        input_path = path / "case.py"
        input_path.write_text("\n".join(code) + "\n", encoding="utf-8")
        rust = path / "program.rs"
        exe = path / ("program.exe" if os.name == "nt" else "program")
        subprocess.run([sys.executable, "-I", str(converter), str(input_path), "-o", str(rust)],
                       env=env, cwd=path, check=True, timeout=60)
        # No input source or Python is available to the translated Rust program.
        input_path.unlink()
        for mode in ("debug", "optimized"):
            flags = [] if mode == "debug" else ["-O"]
            subprocess.run([str(rustc), "--edition=2021", *flags, str(rust), "-o", str(exe)],
                           env=env, cwd=path, check=True, timeout=120)
            actual = subprocess.run([str(exe)], env=env | {"PATH": ""}, cwd=path,
                                    check=True, capture_output=True, timeout=60)
            assert actual.stdout == expected and not actual.stderr, (
                f"{mode}: expected {len(expected)} output bytes, got {len(actual.stdout)}; "
                f"stderr={actual.stderr[-250:]!r}"
            )
            exe.unlink()
            print(f"{mode}: {len(forms) * len(cases)} results match CPython 3.12.16")


if __name__ == "__main__":
    main()
