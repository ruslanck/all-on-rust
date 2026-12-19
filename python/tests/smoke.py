"""Black-box Python CLI tests. Run with CPython; the target can be any binary.

    python3 tests/smoke.py -- python3
    python3 tests/smoke.py --expect-implementation rustpython -- /path/to/binary

Everything executed by the target is synthetic and uses only the standard
library. No dependencies are installed. File-mode tests start outside the
script's directory so a missing script-directory import path is detectable.
"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


FIXTURES = Path(__file__).resolve().with_name("fixtures")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-implementation", metavar="NAME")
    parser.add_argument("--timeout", type=int, default=30, metavar="SECONDS")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    command = options.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        command = [sys.executable]
    target = shutil.which(command[0])
    if target is None:
        parser.error("interpreter not found: " + command[0])
    # Relative paths would otherwise be resolved in the temporary working dir.
    command = [str(Path(target).absolute())] + command[1:]
    if options.timeout < 1:
        parser.error("--timeout must be positive")

    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONOPTIMIZE", None)  # Fixture assertions must remain enabled.
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    failures = []
    count = 0

    def run(name, args, expected, cwd, expect_error=False):
        nonlocal count
        count += 1
        try:
            p = subprocess.run(command + args, cwd=cwd, env=env,
                               stdin=subprocess.DEVNULL, capture_output=True,
                               encoding="utf-8", errors="replace", timeout=options.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}")
            return
        if expect_error:
            same = p.returncode != 0 and expected in (p.stderr + p.stdout)
        else:
            same = p.returncode == 0 and p.stdout.strip() == expected
        if not same:
            failures.append(name)
            print(f"FAIL {name}: exit={p.returncode}; stdout={p.stdout[-1400:]!r}; "
                  f"stderr={p.stderr[-1400:]!r}")
        else:
            print(f"PASS {name}")

    with tempfile.TemporaryDirectory(prefix="rust-python-smoke-") as tmp:
        outer = Path(tmp)
        src = outer / "fixtures with spaces"
        shutil.copytree(FIXTURES, src, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        user_args = ["two words", "Привет"]
        if options.expect_implementation:
            run("implementation", ["-c", "import sys; print(sys.implementation.name)"],
                options.expect_implementation, outer)
        run("-c preserves arguments",
            ["-c", "import sys; assert sys.argv[1:] == ['two words', 'Привет']; print('args-ok')"]
            + user_args, "args-ok", outer)
        run("stdlib json", ["-c", "import json; d = {'ok':[True, None, 42]}; "
                            "assert json.loads(json.dumps(d)) == d; print('json-ok')"],
            "json-ok", outer)
        run("stdlib math", ["-c", "import math; assert math.sqrt(81) == 9; print('math-ok')"],
            "math-ok", outer)
        run("stdlib re", ["-c", r"import re; assert re.fullmatch(r'ab(\d+)', 'ab42')"
                          ".group(1) == '42'; print('re-ok')"], "re-ok", outer)
        run("script, sibling module, relative package import",
            [str(src / "run_file.py")] + user_args, "file-ok", outer)
        run("-m package", ["-m", "probe_package"] + user_args, "module-ok", src)
        run("unhandled exception sets exit status",
            ["-c", "raise ValueError('smoke-error-marker')"], "smoke-error-marker",
            outer, expect_error=True)
    print(f"{count - len(failures)}/{count} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
