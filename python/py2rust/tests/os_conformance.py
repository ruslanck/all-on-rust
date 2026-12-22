"""Read-only process query conformance, CPython 3.12.16 on Linux x86_64.
Every translated runtime and CPython oracle gets an explicit synthetic environment
and synthetic working directory; no real environment is enumerated or queried.
"""
import os
from pathlib import Path
import random
import shutil
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "py2rust.py"
BASE_ENV = {"PATH": "", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8", "AOR_DEMO_PRESENT": "строка 😀",
            "AOR_DEMO_EMPTY": "", "КЛЮЧ": "значение", "aor_demo_case": "case"}
TOOL_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8",
            "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}


def invoke(argv, cwd, env=TOOL_ENV, **kw):
    return sp.run(argv, cwd=cwd, env=env, stdout=sp.PIPE, stderr=sp.PIPE,
                  timeout=90, **kw)


def good(argv, cwd, env=TOOL_ENV, **kw):
    p = invoke(argv, cwd, env, **kw)
    assert p.returncode == 0, (argv, p.stderr[-2000:])
    return p.stdout


def translated(cwd, name, source):
    src = cwd / (name + ".py")
    rs = src.with_suffix(".rs")
    src.write_text(source, encoding="utf-8")
    good([sys.executable, "-I", CONVERTER, src, "-o", rs], cwd)
    return src, rs


def build(rustc, source, binary, cwd, mode):
    good([rustc, "--edition=2021", *mode, source, "-o", binary], cwd)


def sequence_fixture(keys):
    rng = random.Random(53031216)
    lines = ["import os as O", "from os import getenv as g, getcwd as c",
             "from io import BytesIO as B", "from ntpath import basename as n",
             "def arg(s: str) -> str:", "    print('eval', s)", "    return s",
             "print(c(), O.getcwd(), len(c()) > 0)",
             "print(g(arg('AOR_DEMO_PRESENT'), arg('evaluated-default')))",
             "print(g(arg('AOR_DEMO_MISSING'), arg('used-default')))",
             "print(g('AOR_DEMO_EMPTY', arg('ignored-default')))",
             "x = g('AOR_DEMO_PRESENT')", "y = g('AOR_DEMO_MISSING', None)",
             "print(x, y, x != y, y is None, None is not x, bool(g('AOR_DEMO_EMPTY')))",
             "print(f'values:{x}:{y}', str(y), x == 'строка 😀', None == y)",
             "print(x == 'строка 😀' == g('AOR_DEMO_PRESENT'), x == 'different' == y)",
             "print(g('aor_demo_case', 'none') + '!', B(b'x').read(), n('a/b'))",
             "if g('AOR_DEMO_PRESENT'):", "    print('truthy')",
             "if g('AOR_DEMO_EMPTY'):", "    print('not reached')"]
    for i in range(90):
        k = rng.choice(keys)
        default = rng.choice(["", "FALL", "fallback 😀", "S\t\n"])
        lines += [f"a{i} = g({k!r})", f"b{i} = O.getenv({k!r}, None)",
                  f"print(a{i}, a{i} == b{i}, a{i} is None, bool(a{i}))",
                  f"print(g({k!r}, {default!r}), g({k!r}, {default!r}) == {default!r})"]
    return "\n".join(lines)+"\n"


PROBE_MAIN = r'''
fn main() {
    fn text(value: Option<String>) -> String {
        match value {
            None => "none".into(),
            Some(value) => {
                let mut out = String::from("some:");
                for b in value.bytes() {
                    use std::fmt::Write;
                    write!(&mut out, "{:02x}", b).unwrap();
                }
                out
            }
        }
    }
    for i in 0..512 {
        let key = format!("AOR_SYN_{}", i);
        for d in ["", "fallback", "русский 😀"] {
            println!("{} {}", text(py_os::getenv(&key, (1,1))),
                    text(Some(py_os::getenv_default(&key, d.to_string(), (1,1)))));
        }
    }
    for key in ["AOR_DEMO_PRESENT", "AOR_DEMO_EMPTY", "AOR_DEMO_MISSING",
                "КЛЮЧ", "aor_demo_case", "AOR_DEMO_CASE", "a=b", "a\0b"] {
        println!("{}", text(py_os::getenv(key, (1,1))));
    }
    println!("{}", text(Some(py_os::getcwd((1,1)))));
}
'''


def python_probe():
    # Fixed trusted local fixture with no environment enumeration.
    return """import os
def text(v):
    return 'none' if v is None else 'some:' + v.encode('utf-8').hex()
for i in range(512):
    k = 'AOR_SYN_' + str(i)
    for d in ('', 'fallback', 'русский 😀'):
        print(text(os.getenv(k)), text(os.getenv(k, d)))
for k in ('AOR_DEMO_PRESENT', 'AOR_DEMO_EMPTY', 'AOR_DEMO_MISSING', 'КЛЮЧ',
          'aor_demo_case', 'AOR_DEMO_CASE', 'a=b', 'a\\0b'):
    print(text(os.getenv(k)))
print(text(os.getcwd()))
"""


def main():
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3,12,16) or not sys.platform.startswith("linux"):
        raise SystemExit("use CPython 3.12.16 on Linux for these fixtures")
    rustc = shutil.which("rustc")
    if not rustc:
        raise SystemExit("rustc not found")
    rustc = Path(rustc).resolve()
    rng = random.Random(53)
    env = dict(BASE_ENV)
    for i in range(512):
        if i % 3:
            env[f"AOR_SYN_{i}"] = rng.choice(["", "0", "value=other", "😀", "a\nb\t", "е\u0301"]) + (
                str(i) if i % 5 == 0 else "")
    keys = [f"AOR_SYN_{i}" for i in range(40)] + [
        "AOR_DEMO_PRESENT", "AOR_DEMO_EMPTY", "AOR_DEMO_MISSING", "КЛЮЧ", "a=b", "a\0b", "AOR_DEMO_CASE"]
    with tempfile.TemporaryDirectory(prefix="aor-os-fixture-") as tmp:
        cwd = Path(tmp)
        runtime = cwd/"рабочий каталог 😀"
        runtime.mkdir()
        another = runtime/"子目录 space"
        another.mkdir()
        src, rs = translated(cwd, "sequence", sequence_fixture(keys))
        probe, probe_rs = translated(cwd, "probe", "from os import getenv as g\nprint(g('AOR_DEMO_PRESENT'))\n")
        gen = probe_rs.read_text(encoding="utf-8")
        assert gen.count("fn main() {") == 1
        probe_rs.write_text(gen.replace("fn main() {", "fn original_main() {") + PROBE_MAIN, encoding="utf-8")
        bad = [
            ("print(g(''))", "os.getenv requires a nonempty key"),
            ("print(g('BAD_UTF8', 'fallback'))", "os.getenv requires a Unicode scalar environment value"),
            ("print(g('BAD_UTF8'))", "os.getenv requires a Unicode scalar environment value"),
        ]
        err_rs = [(translated(cwd, f"bad{i}", "from os import getenv as g\n"+stmt+"\n")[1], msg) for i,(stmt,msg) in enumerate(bad)]
        _, cwd_rs = translated(cwd, "cwd_only", "from os import getcwd\nprint(getcwd())\n")
        invalid = ["g()", "g(1)", "g('X', 1)", "g('X', default='a')", "g(key='X')", "g('X','a','b')",
                   "g(*[])", "getcwd(1)", "getcwd(x=1)", "O.environ", "O.getenvb(b'X')",
                   "O.getcwdb()", "O.chdir('x')", "O.putenv('X','a')", "O.system('false')",
                   "len(g('X'))", "g('X') < 'a'", "g('X') is 'a'", "g('X') + 'a'",
                   "from os import *", "from os import getenv as print", "__annotations__=g('X')"]
        reject = cwd/"reject.py"; dest = cwd/"reject.rs"
        for stmt in invalid:
            reject.write_text("import os as O\nfrom os import getenv as g, getcwd\n"+stmt+"\n", encoding="utf-8")
            for mode in ("stdout", "new", "existing"):
                if mode == "existing": dest.write_bytes(b"unchanged")
                out = invoke([sys.executable, "-I", CONVERTER, reject, *([] if mode=="stdout" else ["-o",dest])], cwd)
                assert out.returncode and not out.stdout and b"reject.py:3:" in out.stderr, out
                assert dest.read_bytes() == b"unchanged" if mode == "existing" else not dest.exists()
            dest.unlink()
        oracle_src = python_probe()
        binary = cwd/"check"
        for mode in ([],["-O"]):
            build(rustc, rs, binary, cwd, mode)
            lines = 0
            for folder in (runtime, another):
                expected = good([sys.executable, "-I", "-X", "utf8", src], folder, env)
                assert good([binary],folder,env) == expected
                lines += len(expected.splitlines())
            build(rustc, probe_rs, binary, cwd, mode)
            cases = 0
            for folder in (runtime, another):
                expected = good([sys.executable,"-I","-X","utf8","-c",oracle_src],folder,env)
                assert good([binary],folder,env) == expected
                cases += len(expected.splitlines())
            invalid_utf8_env = {k.encode(): v.encode() for k,v in BASE_ENV.items()}
            invalid_utf8_env[b"BAD_UTF8"] = b"\xff"
            good([sys.executable, "-I", "-X", "utf8", "-c",
                  "import os; assert os.getenv('BAD_UTF8') == chr(0xdcff)"], runtime, invalid_utf8_env)
            for source, msg in err_rs:
                build(rustc, source, binary, cwd, mode)
                p = invoke([binary], runtime, invalid_utf8_env)
                assert p.returncode == 1 and not p.stdout and msg.encode() in p.stderr, p
            build(rustc, cwd_rs, binary, cwd, mode)
            raw_folder = os.fsencode(cwd)+b"/bad_\xff"
            os.mkdir(raw_folder)
            try:
                good([sys.executable,"-I","-X","utf8","-c",
                     "import os; assert os.getcwd().endswith(chr(0xdcff))"], raw_folder, env)
                p = invoke([binary],raw_folder,env)
                assert p.returncode == 1 and not p.stdout and b"os.getcwd requires a Unicode scalar path" in p.stderr
            finally:
                os.rmdir(raw_folder)
            deleted = cwd/"deleted"
            deleted.mkdir()
            p = invoke([sys.executable,"-I","-X","utf8","-c",
                        "import os; os.rmdir(os.getcwd()); os.getcwd()"], deleted, env)
            diagnostic = b"FileNotFoundError: [Errno 2] No such file or directory"
            assert p.returncode == 1 and p.stderr.splitlines()[-1]==diagnostic, p
            deleted.mkdir()
            # Delete only this exact empty test directory after child chdir.
            p = invoke([binary],deleted,env,preexec_fn=lambda: os.rmdir(deleted))
            assert p.returncode==1 and not p.stdout and diagnostic in p.stderr, p
            print(f"PASS {mode or ['debug']}: {lines} translated CLI lines, {cases} native synthetic observations, 5 diagnostics/guards")
        print(f"PASS {len(invalid)} atomic rejection fixtures in three output modes")


if __name__ == "__main__":
    main()
