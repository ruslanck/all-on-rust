"""Differential checks of native urllib.parse.quote against CPython 3.12.16."""

import argparse
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    pattern = "abcXYZ09/-._~ +%&é茶🧪\r\n\0"
    yield "", ""
    yield "", "é\ud800/%\n"
    yield pattern, ""
    yield pattern, "/"
    yield pattern, "😀é /%\n\ud800"
    yield pattern, "".join(map(chr, range(128)))
    ascii_run = "".join(map(chr, range(128)))
    yield ascii_run, ""
    yield ascii_run, "/"
    for cp in range(128):
        yield ascii_run, chr(cp)
    for cp in (0x7f, 0x80, 0x7ff, 0x800, 0xd7ff, 0xe000, 0xfffd, 0xffff,
               0x10000, 0x10ffff, 0x2028, 0x2029, 0xfeff, 0x301, 0x200d):
        yield "A/" + chr(cp) + "+", chr(cp) + "/"
    rng = random.Random(39611)
    for _ in range(310):
        width = rng.randrange(1, 36)
        sample = []
        for _ in range(width):
            cp = rng.randrange(0x110000 - 2048)
            sample.append(chr(cp if cp < 0xd800 else cp + 2048))
        yield "".join(sample) + pattern, "".join(rng.choices(pattern, k=width // 2))
    yield pattern * 8192, " \x7f🧪"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if sys.version_info[:3] != (3, 12, 16):
        parser.error("use the pinned reference CPython 3.12.16")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = str(opts.converter.resolve())
    rustc = str(Path(rustc).resolve())
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    code = ["import urllib.parse", "import urllib.parse as u",
            "from urllib import parse as p", "from urllib.parse import quote as q"]
    calls = []
    expected = []
    for value, safe in fixtures():
        calls += [f"    print(urllib.parse.quote({value!r}))",
                  f"    print(u.quote({value!r}, {safe!r}))",
                  f"    print(p.quote({value!r}, safe={safe!r}))",
                  f"    print(q(safe={safe!r}, string={value!r}))"]
        expected += [quote(value), quote(value, safe), quote(value, safe), quote(value, safe)]
    blocks = []
    for offset in range(0, len(calls), 96):
        name = f"fixture_{offset}"
        code += [f"def {name}() -> None:", *calls[offset:offset+96]]
        blocks.append(name + "()")
    code += blocks
    # Preserve native NUL or line breaks when an ASCII character is declared safe.
    oracle = ("\n".join(expected) + "\n").encode()
    with tempfile.TemporaryDirectory(prefix="aor-quote-conf-") as temp:
        path = Path(temp)
        py = path / "case.py"
        py.write_text("\n".join(code) + "\n", encoding="utf-8")
        rust = path / "program.rs"
        exe = path / ("program.exe" if os.name == "nt" else "program")
        subprocess.run([sys.executable, "-I", converter, str(py), "-o", str(rust)],
                       cwd=path, env=env, check=True, timeout=60)
        py.unlink()
        for mode, flags in (("debug", []), ("optimized", ["-O"])):
            subprocess.run([rustc, "--edition=2021", *flags, str(rust), "-o", str(exe)],
                           cwd=path, env=env, check=True, timeout=120)
            actual = subprocess.run([str(exe)], env=env | {"PATH": ""}, cwd=path,
                                    check=True, capture_output=True, timeout=90)
            assert actual.stdout == oracle and not actual.stderr, (
                f"{mode}: expected {len(oracle)} bytes, got {len(actual.stdout)}; "
                f"stderr={actual.stderr[-250:]!r}"
            )
            exe.unlink()
            print(f"{mode}: {len(calls)} results match CPython 3.12.16")


if __name__ == "__main__":
    main()
