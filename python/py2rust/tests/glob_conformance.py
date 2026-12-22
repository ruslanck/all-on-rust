"""Glob('*') direct-loop conformance against CPython 3.12.16 on Linux.

Every enumeration uses a dedicated synthetic working directory, and every
filename is manufactured by this fixture. No user directories or contents read.
"""
from pathlib import Path
from collections import Counter
import os
import random
import shutil
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "py2rust.py"
ENV = {"PATH": "", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
TOOL_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1"}
UNICODE = b"glob.iglob requires Unicode scalar filenames"
LIMIT = b"glob.iglob supports at most 4096 visible names and 1048576 UTF-8 bytes"


def run(argv, cwd, env=ENV, **kw):
    return sp.run(argv, cwd=cwd, env=env, stdout=sp.PIPE, stderr=sp.PIPE,
                  timeout=90, **kw)


def good(argv, cwd, env=ENV, **kw):
    p = run(argv, cwd, env, **kw)
    assert p.returncode == 0, (p.returncode, p.stderr[-2000:])
    return p.stdout


def build(root, text, rustc, flags):
    src, rust, binary = root / "synthetic input.py", root / "test.rs", root / "test"
    src.write_text(text, encoding="utf-8")
    good([sys.executable, CONVERTER, src, "-o", rust], root, TOOL_ENV)
    good([rustc, "--edition=2021", *flags, rust, "-o", binary], root, TOOL_ENV)
    return src, binary


def names(raw):
    """Frame each exact scalar name by its character length (even with newlines)."""
    text = raw.decode("utf-8")
    result = []
    pos = 0
    while pos < len(text):
        end = text.index("\n", pos)
        n = int(text[pos:end])
        pos = end + 1
        result.append(text[pos:pos+n])
        pos += n
        assert text[pos] == "\n"
        pos += 1
    return Counter(result)


def compare(src, binary, cwd):
    ref = names(good([sys.executable, "-I", "-X", "utf8", src], cwd))
    actual = names(good([binary], cwd))
    assert actual == ref, (actual - ref, ref - actual)
    return ref.total()


def exercise(root, rustc, flags):
    source = """import glob as G
from glob import iglob as scan
def marker() -> str:
    return "marker"
for a in G.iglob("*"):
    print(len(a))
    print(a)
for b in scan("*"):
    print(len(b))
    print(b)
"""
    src, exe = build(root, source, rustc, flags)
    checked = 0
    tests = 0
    isolate = root / "synthetic dirs"
    isolate.mkdir()
    d = isolate / "empty"
    d.mkdir()
    checked += compare(src, exe, d); tests += 1
    d = isolate / "mixed"
    d.mkdir()
    for name in ("ascii", "a b", "line\nnext", "tab\tname", "cr\rname",
                 "русский", "中文😀", "😀", "é", "e\u0301", "??", "[abc]",
                 "star*", "-", " .not-hidden", ".hidden", "...", ".😀"):
        (d / name).touch()
    (d / "dir").mkdir()
    (d / "dir" / "inside").touch()
    (d / ".hidden-dir").mkdir()
    (d / "dir-link").symlink_to("dir", target_is_directory=True)
    (d / "bad-link").symlink_to("absent")
    (d / ".hidden-link").symlink_to("dir")
    os.mkfifo(d / "fifo")
    os.close(os.open(os.fsencode(d) + b"/.hidden-\xff", os.O_CREAT | os.O_WRONLY, 0o600))
    checked += compare(src, exe, d); tests += 1
    rng = random.Random(55)
    alphabet = ["a","b","é","e\u0301"," ","*","?","\n","\t","😀","字","А","\u0085"]
    for i in range(32):
        d = isolate / f"case{i}"
        d.mkdir()
        for j in range(rng.randrange(1, 26)):
            tail = "".join(rng.choices(alphabet, k=rng.randrange(1, 12)))
            name = (".hidden-" if j % 4 == 0 else "visible-") + str(j) + tail
            (d / name).touch()
        checked += compare(src, exe, d); tests += 1
    d = isolate / "max"
    d.mkdir()
    for i in range(4096):
        (d / f"entry-{i:04d}").touch()
    (d / ".hidden").touch()
    assert compare(src, exe, d) == 8192
    checked += 8192; tests += 1
    (d / "too-many").touch()
    p = run([exe], d)
    assert p.returncode == 1 and not p.stdout and LIMIT in p.stderr and b"runtime error:" in p.stderr
    d = isolate / "nonunicode"
    d.mkdir()
    os.close(os.open(os.fsencode(d) + b"/file-\xff", os.O_CREAT | os.O_WRONLY, 0o600))
    p = run([exe], d)
    assert p.returncode == 1 and not p.stdout and UNICODE in p.stderr and b"runtime error:" in p.stderr
    d = isolate / "permission"
    d.mkdir()
    (d / "visible").touch()
    d.chmod(0o100)
    try:
        # Non-root processes see an inaccessible directory and obtain no names;
        # root-like test environments may be allowed to read it.
        checked += compare(src, exe, d); tests += 1
    finally:
        d.chmod(0o700)
    # A subprocess may have its cwd removed after chdir and before execution.
    # CPython -I can start with this intentionally deleted synthetic cwd.
    py_cwd = isolate / "deleted-py"
    rs_cwd = isolate / "deleted-rs"
    py_cwd.mkdir();rs_cwd.mkdir()
    py = run([sys.executable, "-I", "-X", "utf8", src], py_cwd, preexec_fn=lambda: os.rmdir(py_cwd))
    rs = run([exe], rs_cwd, preexec_fn=lambda: os.rmdir(rs_cwd))
    assert py.returncode == 0 and rs.returncode == 0 and py.stdout == rs.stdout == b"", (py.stderr, rs.stderr)
    tests += 1
    # A loop is not enumerated unless reached, even if the cwd contains invalid names.
    src, exe = build(root, """from glob import iglob
if False:
    for x in iglob("*"):
        print(x)
print(7)
""", rustc, flags)
    assert good([exe], isolate / "nonunicode") == b"7\n"
    print(f"PASS {flags or ['debug']}: {tests} isolated directories, {checked} visible name observations, 2 explicit guards and lazy loop")


def atomic(root):
    source = root / "synthetic input.py"
    out = root / "existing.rs"
    forms = [
        "G.iglob('*')", "print(I('*'))", "x=I('*')",
        "for x in I('a*'):\n    pass", "for x in I('**'):\n    pass",
        "for x in I('./*'):\n    pass", "for x in I('/tmp/*'):\n    pass",
        "for x in I('../*'):\n    pass", "for x in I(b'*'):\n    pass",
        "for x in I():\n    pass", "for x in I('*', True):\n    pass",
        "for x in I('*', recursive=True):\n    pass",
        "for x in I('*', root_dir='.'): \n    pass", "for x in I('*', include_hidden=True):\n    pass",
        "for x in I('*', dir_fd=1):\n    pass", "for x in I(pathname='*'):\n    pass",
        "for x in I('*'+''):\n    pass", "for x in I(*['*']):\n    pass",
        "for x in G.glob('*'):\n    pass", "from glob import glob", "from glob import *",
        "from glob import iglob as print", "import glob as __annotations__",
    ]
    for stmt in forms:
        source.write_text("import glob as G\nfrom glob import iglob as I\n" + stmt + "\n", encoding="utf-8")
        for mode in ("stdout", "new", "existing"):
            out.unlink(missing_ok=True)
            if mode == "existing":
                out.write_bytes(b"keep")
            p = run([sys.executable, CONVERTER, source, *([] if mode=="stdout" else ["-o",out])], root, TOOL_ENV)
            assert p.returncode and not p.stdout, stmt
            assert b"synthetic input.py:3:" in p.stderr, (stmt,p.stderr)
            assert out.read_bytes() == b"keep" if mode == "existing" else not out.exists()
    print(f"PASS {len(forms)} atomic rejection fixtures in three output modes")


def main():
    if not sys.platform.startswith("linux") or sys.maxsize != (1 << 63)-1:
        raise SystemExit("fixture requires Linux x86_64")
    if sys.version_info[:3] != (3,12,16):
        raise SystemExit("fixture requires CPython 3.12.16")
    rustc = shutil.which("rustc")
    if rustc is None:
        raise SystemExit("rustc not found")
    with tempfile.TemporaryDirectory(prefix="aor-glob-") as tmp:
        root = Path(tmp)
        for i, flags in enumerate(([], ["-O"])):
            mode = root / str(i)
            mode.mkdir()
            exercise(mode, rustc, flags)
        atomic(root)


if __name__ == "__main__":
    main()
