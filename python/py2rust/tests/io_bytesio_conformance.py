"""Offline BytesIO cursor/alias conformance against CPython 3.12.16.

Compile real translated Rust fixtures plus an exhaustive native-state probe.
All input is synthetic and there is no filesystem access from the buffer.
"""
import io
import os
from pathlib import Path
import random
import shutil
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "py2rust.py"
MAX = sys.maxsize
MIN = -MAX - 1
ENV = {**os.environ, "PATH": ""}


def invoke(argv, cwd, **kw):
    return sp.run(argv, cwd=cwd, stdout=sp.PIPE, stderr=sp.PIPE, timeout=90, **kw)


def good(argv, cwd, **kw):
    result = invoke(argv, cwd, **kw)
    assert result.returncode == 0, (argv, result.stderr[-2000:])
    return result.stdout


def translate(src, rs, cwd):
    src = Path(src)
    good([sys.executable, "-I", CONVERTER, src, "-o", rs], cwd)


def build(rustc, source, binary, cwd, mode):
    good([rustc, "--edition=2021", *mode, source, "-o", binary], cwd)


def oracle(src, cwd):
    return good([sys.executable, "-I", "-c",
        "import runpy,sys;sys.stdout.reconfigure(newline='\\n');runpy.run_path(sys.argv[1])",
        src], cwd)


def sequence_fixture():
    rng = random.Random(52031216)
    lines = ["from io import BytesIO as B", "import io as M",
             "from array import array as A", "from binascii import hexlify as H",
             "from struct import pack as P",
             "a = A('B')", "a.append(255)", "a.append(0)",
             "r = M.BytesIO(a.tobytes())", "a.append(7)",
             "print(r.read(1), r.tell(), H(r.read()), r.tell())",
             "r = B(P('<I', 12345))", "print(r.read(), r.tell())",
             "r = B(b'abcdef')", "alias = r",
             "print(r.seek(r.seek(1), alias.seek(2)), r.tell())",
             "print(r.seek(0), alias.read(r.seek(1)), r.tell())",
             "r = B(b'z')", "print(r.read(), alias.tell())",
             "print(B().read(), bool(B()), B().tell())"]
    for i in range(52):
        data = bytes(rng.randrange(256) for _ in range(rng.randrange(65)))
        lines += [f"a{i} = b{i} = B({data!r})", f"print(a{i}.tell(), b{i}.tell())"]
        pos = 0
        for j in range(12):
            name = f"a{i}" if j % 2 else f"b{i}"
            if j % 3 == 0:
                whence = rng.randrange(3)
                offset = rng.randrange(128) - (64 if whence else 0)
                pos = (offset if whence == 0 else
                       max(0, (pos if whence == 1 else len(data)) + offset))
                lines += [f"print({name}.seek({offset}, {whence}), a{i}.tell(), b{i}.tell())"]
            else:
                n = rng.choice([None, 0, 1, 2, -1, -7, 100, MAX, MIN])
                lines += [f"print({name}.read({n}), a{i}.tell(), b{i}.tell())"]
                if pos < len(data):
                    pos += max(0, min(len(data) - pos, n if n is not None and n >= 0 else len(data)))
    lines += [f"r=B({(bytes(range(256))*256)!r})",
              "print(r.seek(65535), r.read(), r.tell())",
              f"print(r.seek({MAX}), r.read(), r.tell())",
              f"print(r.seek({MIN},1), r.read(1), r.tell())"]
    return "\n".join(lines)+"\n"


# Use translated runtime verbatim; replace only the entry point of a synthetic
# generated probe, not the implementation. All values in this direct probe
# are finite bounds on the committed type/size domain.
NATIVE_MAIN = r'''
fn main() {
    let offsets = [-100_000_i128, -129, -65, -2, -1, 0, 1, 2, 65, 129, 100_000];
    let sizes = [isize::MIN as i128, -100_000, -2, -1, 0, 1, 2, 17, 128, isize::MAX as i128];
    for len in 0..=64usize {
        let data: Vec<u8> = (0..len).map(|i| (i * 17 + len) as u8).collect();
        let initial = [0_i128, 1, len as i128 / 2, len as i128, len as i128 + 1,
                       65536, isize::MAX as i128];
        for start in initial {
            for w in 0..=2_i128 {
                for offset in offsets {
                    if w == 0 && offset < 0 { continue; }
                    if w == 1 && start + offset > isize::MAX as i128 { continue; }
                    for n in sizes {
                        let b = py_io::Buffer::new(py_bytes::Bytes::from_slice(&data), (1,1));
                        let a = b.clone();
                        a.seek(start, 0, (1,1));
                        let p = b.seek(offset, w, (1,1));
                        let value = a.read(n, (1,1));
                        println!("{} {} {} {}", p, a.tell(), b.tell(), value.text());
                    }
                }
            }
        }
    }
}
'''


def native_oracle():
    lines = []
    offsets = [-100_000, -129, -65, -2, -1, 0, 1, 2, 65, 129, 100_000]
    sizes = [MIN, -100_000, -2, -1, 0, 1, 2, 17, 128, MAX]
    for length in range(65):
        data = bytes((i*17 + length) % 256 for i in range(length))
        for start in [0, 1, length//2, length, length+1, 65536, MAX]:
            for w in range(3):
                for offset in offsets:
                    if w == 0 and offset < 0 or w == 1 and start+offset > MAX:
                        continue
                    for n in sizes:
                        a = b = io.BytesIO(data)
                        a.seek(start)
                        p = b.seek(offset, w)
                        val = a.read(n)
                        lines.append(f"{p} {a.tell()} {b.tell()} {val!r}\n")
    return "".join(lines).encode("ascii")


def main():
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3,12,16):
        raise SystemExit("use CPython 3.12.16 for this conformance suite")
    rustc = shutil.which("rustc")
    if not rustc:
        raise SystemExit("rustc not found")
    rustc = Path(rustc).resolve()
    with tempfile.TemporaryDirectory(prefix="aor-io-") as tmp:
        cwd = Path(tmp)
        runtime = cwd/"runtime"
        runtime.mkdir()
        src = cwd/"fixture.py"
        rs = cwd/"fixture.rs"
        src.write_text(sequence_fixture(), encoding="utf-8")
        expected = oracle(src, cwd)
        translate(src, rs, cwd)
        src.unlink()
        probe = cwd/"probe.py"
        probe.write_text("from io import BytesIO as B\nprint(B().tell())\n", encoding="utf-8")
        probe_rs = cwd/"probe.rs"
        translate(probe, probe_rs, cwd)
        probe.unlink()
        gen = probe_rs.read_text(encoding="utf-8")
        assert gen.count("fn main() {") == 1
        probe_rs.write_text(gen.replace("fn main() {", "fn original_main() {") + NATIVE_MAIN, encoding="utf-8")
        native_expected = native_oracle()
        bad = [
            ("B().read("+str(MAX+1)+")", "OverflowError: cannot fit 'int' into an index-sized integer"),
            ("B().read("+str(MIN-1)+")", "OverflowError: cannot fit 'int' into an index-sized integer"),
            ("B().seek("+str(MAX+1)+")", "OverflowError: Python int too large to convert to C ssize_t"),
            ("B().seek("+str(MIN-1)+")", "OverflowError: Python int too large to convert to C ssize_t"),
            ("B().seek(0,2147483648)", "OverflowError: Python int too large to convert to C int"),
            ("B().seek(0,-2147483649)", "OverflowError: Python int too large to convert to C int"),
            ("B().seek(-1)", "ValueError: negative seek value -1"),
            ("B().seek(-1,4)", "ValueError: invalid whence (4, should be 0, 1 or 2)"),
            ("B(b'x').seek("+str(MAX)+",2)", "OverflowError: new position too large"),
            ("b=B()\nb.seek("+str(MAX)+")\nb.seek(1,1)", "OverflowError: new position too large"),
            ("B().seek("+str(MAX+1)+",2147483648)", "OverflowError: Python int too large to convert to C ssize_t"),
            ("B().seek(-1,2147483648)", "OverflowError: Python int too large to convert to C int"),
        ]
        error_rs = []
        for i,(statement, error) in enumerate(bad):
            path = cwd/f"bad{i}.py"
            path.write_text("from io import BytesIO as B\n"+statement+"\n", encoding="utf-8")
            oracle_error = invoke([sys.executable, "-I", path], cwd)
            assert oracle_error.returncode and oracle_error.stderr.decode().splitlines()[-1] == error
            target = cwd/f"bad{i}.rs"
            translate(path, target, cwd)
            path.unlink()
            error_rs.append((target,error))
        guard = cwd/"guard.py"
        guard.write_text("from io import BytesIO as B\nB("+repr(b"x"*65537)+")\n",encoding="utf-8")
        guard_rs = cwd/"guard.rs"
        translate(guard,guard_rs,cwd)
        guard.unlink()
        error_rs.append((guard_rs,"io.BytesIO supports at most 65536 initial bytes"))
        invalid = ["B(None)", "B(b'', b'')", "B(b'',initial_bytes=b'')", "B().read(True)",
                   "B().seek(1, False)", "B().seek(0, whence=0)", "B().read(size=1)",
                   "B().tell(0)", "B().write(b'x')", "B().close()", "B().getvalue()",
                   "B().getbuffer()", "B().closed", "len(B())", "print(B())", "B() == B()",
                   "from io import StringIO", "from io import BytesIO as bool",
                   "__builtins__=B()", "with B() as f:\n    pass"]
        for invalid_src in invalid:
            r = cwd/"reject.py"
            dest = cwd/"reject.rs"
            r.write_text("from io import BytesIO as B\n"+invalid_src+"\n",encoding="utf-8")
            for mode in ("stdout","new","existing"):
                if mode == "existing": dest.write_bytes(b"unchanged")
                cmd = [sys.executable,"-I",CONVERTER,r]
                if mode != "stdout": cmd += ["-o",dest]
                result = invoke(cmd,cwd)
                assert result.returncode and not result.stdout
                assert b"reject.py:2:" in result.stderr, result.stderr
                assert dest.read_bytes() == b"unchanged" if mode == "existing" else not dest.exists()
            dest.unlink()
        binary = cwd/("check.exe" if os.name == "nt" else "check")
        for mode in ([],["-O"]):
            build(rustc,rs,binary,cwd,mode)
            assert good([binary],runtime,env=ENV)==expected
            build(rustc,probe_rs,binary,cwd,mode)
            assert good([binary],runtime,env=ENV)==native_expected
            for source,error in error_rs:
                build(rustc,source,binary,cwd,mode)
                result = invoke([binary],runtime,env=ENV)
                assert result.returncode == 1 and not result.stdout and result.stderr.decode().strip().endswith(error), result.stderr
            print(f"PASS {mode or ['debug']}: {expected.count(bytes([10]))} CLI lines, {native_expected.count(bytes([10]))} native cursor/byte states, {len(error_rs)} errors/guards",flush=True)
        print(f"PASS {len(invalid)} atomic rejection fixtures in three output modes")


if __name__ == "__main__":
    main()
