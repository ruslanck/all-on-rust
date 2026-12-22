"""Differential checks of native HTTPStatus(...).phrase against CPython 3.12.16."""

import argparse
from http import HTTPStatus
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
I128_MIN = -(1 << 127)
I128_MAX = (1 << 127) - 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 16):
        parser.error("use the pinned reference CPython 3.12.16")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = str(opts.converter.resolve())
    rustc = str(Path(rustc).resolve())
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    forms = [
        ("import http", "http.HTTPStatus", str),
        ("import http as h", "h.HTTPStatus", lambda n: f"+{n}"),
        ("from http import HTTPStatus", "HTTPStatus", hex),
        ("from http import HTTPStatus as S", "S", lambda n: f"{n//100}_{n%100:02d}"),
    ]
    assert len(HTTPStatus) == 62
    docs = [declaration for declaration, _, _ in forms]
    oracle = []
    for _, name, fmt in forms:
        for member in HTTPStatus:
            docs.append(f"print({name}({fmt(member.value)}).phrase)")
            oracle.append(member.phrase)
    docs.extend(("if False:", "    print(S(-5).phrase)"))
    invalid = [I128_MIN, I128_MIN + 1, -(1 << 63), -1, 0, 99, 104, 199, 209, 225, 227,
               299, 306, 309, 419, 420, 427, 430, 432, 450, 499, 509, 512, 599,
               600, 65535, (1 << 63) - 1, I128_MAX]
    with tempfile.TemporaryDirectory(prefix="aor-http-conf-") as temp:
        path = Path(temp)
        py = path / "case.py"
        rust = path / "program.rs"
        exe = path / ("program.exe" if os.name == "nt" else "program")

        def translate(src):
            py.write_text(src + "\n", encoding="utf-8")
            subprocess.run([sys.executable, "-I", converter, str(py), "-o", str(rust)],
                           cwd=path, env=env, check=True, timeout=60)
            py.unlink()

        def run(flags):
            subprocess.run([rustc, "--edition=2021", *flags, str(rust), "-o", str(exe)],
                           cwd=path, env=env, check=True, timeout=90)
            actual = subprocess.run([str(exe)], env=env | {"PATH": ""}, cwd=path,
                                    check=False, capture_output=True, timeout=25)
            exe.unlink()
            return actual

        for mode, flags in (("debug", []), ("optimized", ["-O"])):
            translate("\n".join(docs))
            actual = run(flags)
            assert actual.returncode == 0 and not actual.stderr, actual
            assert actual.stdout == ("\n".join(oracle) + "\n").encode(), actual
            for pos, code in enumerate(invalid):
                decl, name, _ = forms[pos % len(forms)]
                try:
                    HTTPStatus(code)
                except ValueError as exc:
                    expected = f"ValueError: {exc}"
                else:
                    raise AssertionError(f"invalid fixture {code} is an enum member")
                translate(f"{decl}\nprint({name}({code}).phrase)")
                actual = run(flags)
                assert actual.returncode == 1 and not actual.stdout, actual
                assert actual.stderr.endswith(f"case.py:2:7: runtime error: {expected}\n".encode()), actual
            print(f"{mode}: {len(oracle)} results and {len(invalid)} errors match CPython 3.12.16")


if __name__ == "__main__":
    main()
