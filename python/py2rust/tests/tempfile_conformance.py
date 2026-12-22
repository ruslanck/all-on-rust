"""Linux x86_64 synthetic private-root tests; CPython 3.12.16 and native Rust.
No tests read existing directories or user environment values at runtime.
"""
from pathlib import Path
import os
import shutil
import stat
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "py2rust.py"
ENV = {"PATH": "", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
TOOLS = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1"}


def run(argv, cwd, env=ENV, **kw):
    return sp.run(argv, cwd=cwd, env=env, stdout=sp.PIPE, stderr=sp.PIPE,
                  timeout=90, **kw)


def good(argv, cwd, env=ENV, **kw):
    out = run(argv, cwd, env, **kw)
    assert out.returncode == 0, (out.returncode, out.stdout, out.stderr)
    return out.stdout


def build(root, text, rustc, flags):
    src, rust, binary = root / "synthetic input.py", root / "test.rs", root / "test"
    src.write_text(text, encoding="utf-8")
    good([sys.executable, CONVERTER, src, "-o", rust], root, TOOLS)
    good([rustc, "--edition=2021", *flags, rust, "-o", binary], root, TOOLS)
    return src, binary


def normal(raw, private):
    results, paths = [], {}
    for line in raw.decode().splitlines():
        p = Path(line)
        if p.parent == private:
            assert p.name.startswith("tmp")
            results.append(paths.setdefault(p, f"<tmp{len(paths)}>"))
        else:
            results.append(line)
    return results


def exercise(root, rustc, flags):
    private = root / "synthetic privé 😀"
    private.mkdir(mode=0o700)
    env = {**ENV, "TMPDIR": str(private)}
    sentinel = private / "keep"
    sentinel.mkdir(mode=0o700)
    marker = sentinel / "marker"
    marker.write_text("synthetic keep", encoding="utf-8")
    source = """import tempfile as F
from tempfile import TemporaryDirectory as T
def inner() -> str:
    with T() as path:
        print(path)
        return path
for i in range(4):
    with F.TemporaryDirectory() as outer:
        print(outer)
        if i == 0:
            continue
        with T() as nested:
            print(nested)
            print(nested != outer)
            if i == 2:
                break
        print(nested)
print(outer)
print(inner())
with T() as p:
    print(p)
    p = "not a directory"
    print(p)
print(p)
"""
    src, binary = build(root, source, rustc, flags)
    ref = good([sys.executable, "-I", "-u", src], root, env)
    assert list(private.iterdir()) == [sentinel]
    actual = good([binary], root, env)
    assert list(private.iterdir()) == [sentinel]
    assert normal(actual, private) == normal(ref, private)
    assert marker.read_text() == "synthetic keep"
    checks = 1

    source = """from tempfile import TemporaryDirectory as T
with T() as a:
    print(a)
    with T() as b:
        print(b)
        print(b'x'[7])
"""
    src, binary = build(root, source, rustc, flags)
    for command in ([sys.executable, "-I", "-u", src], [binary]):
        out = run(command, root, env)
        assert out.returncode != 0 and b"IndexError" in out.stderr
        assert list(private.iterdir()) == [sentinel] and marker.read_text() == "synthetic keep"
        ref = normal(out.stdout, private) if command[0] == sys.executable else ref
        assert normal(out.stdout, private) == ref
        checks += 1

    src, binary = build(root, "import tempfile\nwith tempfile.TemporaryDirectory() as p:\n    print(p)\n", rustc, flags)
    public = root / "public"
    public.mkdir(mode=0o755)
    alias = root / "root link"
    alias.symlink_to(private, target_is_directory=True)
    ancestor = root / "ancestor link"
    ancestor.symlink_to(root, target_is_directory=True)
    for invalid in (None, "", ".", str(public), str(alias),
                    str(ancestor / private.name), str(private) + "/", str(private) + "/.",
                    str(private) + "/../" + private.name, str(root/"missing")):
        badenv = ENV if invalid is None else {**ENV, "TMPDIR": invalid}
        out = run([binary], root, badenv)
        assert out.returncode != 0 and b"tempfile requires" in out.stderr, (invalid, out)
        assert list(private.iterdir()) == [sentinel] and not list(public.iterdir())
        checks += 1
    out = run([binary], root, env, umask=0o700)
    assert out.returncode != 0 and b"umask" in out.stderr and list(private.iterdir()) == [sentinel]
    checks += 1

    # Native module lifetime harness permits deterministic mutation after
    # Guard construction, strictly inside a disposable synthetic root.
    module = str(ROOT / "native/tempfile.rs").replace("\\", "\\\\").replace('"', '\\"')
    harness = root / "probe.rs"
    harness.write_text('''
mod py_rt {
    pub type Pos = (usize,usize);
    pub fn fail(_: Pos, msg: &str) -> ! {
        eprintln!("{}",msg);
        super::py_tempfile::cleanup_all();
        std::process::exit(1)
    }
}
#[path="''' + module + '''"]
mod py_tempfile;
fn main() {
    let g = py_tempfile::Guard::new((1,1));
    println!("{}",g.path());
    let mut line = String::new();
    std::io::stdin().read_line(&mut line).unwrap();
    drop(g);
}
''', encoding="utf-8")
    probe = root / "probe"
    good([rustc, "--edition=2021", *flags, harness, "-o", probe], root, TOOLS)
    for mutation in ("nonempty", "replacement", "symlink", "parent", "normal"):
        runtime_root = root / mutation
        runtime_root.mkdir(mode=0o700)
        proc = sp.Popen([probe], cwd=root, env={**ENV,"TMPDIR":str(runtime_root)},
                        stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        try:
            path = Path(proc.stdout.readline().strip())
            assert path.parent == runtime_root and stat.S_IMODE(path.stat().st_mode)==0o700
            other = path.with_name("original")
            if mutation == "nonempty":
                (path/"keep").write_text("owned dir nonempty")
            elif mutation in ("replacement", "symlink"):
                path.rename(other)
                if mutation == "replacement":
                    path.mkdir(mode=0o700)
                else:
                    path.symlink_to(sentinel, target_is_directory=True)
            elif mutation == "parent":
                runtime_root.rename(root/"old parent")
                runtime_root.mkdir(mode=0o700)
                path.mkdir(mode=0o700)
            _, stderr = proc.communicate("\n", timeout=15)
            if mutation == "normal":
                assert proc.returncode == 0 and not path.exists()
            else:
                assert proc.returncode != 0 and "cleanup refused" in stderr
                assert path.exists()
                if mutation in ("replacement","symlink"):
                    assert other.is_dir()
                if mutation == "parent":
                    assert (root/"old parent"/path.name).is_dir()
                if mutation == "nonempty":
                    assert (path/"keep").read_text() == "owned dir nonempty"
                assert marker.read_text() == "synthetic keep"
            checks += 1
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=15)
    return checks


def main():
    if not sys.platform.startswith("linux") or os.uname().machine != "x86_64":
        print("SKIP: requires Linux x86_64")
        return
    rustc = shutil.which("rustc")
    assert rustc
    count = 0
    with tempfile.TemporaryDirectory(prefix="aor-tempfile-test-", dir=Path.cwd()) as temp:
        for index, flags in enumerate(([], ["-O"])):
            root = Path(temp).resolve() / str(index)
            root.mkdir(mode=0o700)
            count += exercise(root, rustc, flags)
    print(f"PASS tempfile {count} lifecycle, diagnostics and mutation checks; debug and -O")


if __name__ == "__main__":
    main()
