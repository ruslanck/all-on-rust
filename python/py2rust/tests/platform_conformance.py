#!/usr/bin/env python3
"""Offline CPython vs generated Rust platform.system() on the running target."""
import os
import platform
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import platform as P\nfrom platform import system as OS\n"

def run(args, cwd, native=False, extra=None):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    if native:
        env["PATH"] = ""
    if extra:
        env.update(extra)
    return sp.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)

def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace")[-2000:])

def main():
    assert sys.version_info[:3] == (3, 12, 16)
    assert platform.system() in ("Linux", "Windows", "Darwin"), "run this test on a supported ordinary host"
    fixtures = [
        """import platform
from platform import system
def get_name() -> str:
    return OS()
name: str = get_name()
alias = name
print(name, alias, len(name), bool(name))
print("OS: " + platform.system())
print(P.system(), system(), alias == OS())
print(False and bool(OS()), True or bool(P.system()))
print(OS() == "Linux", OS() == "Windows", OS() == "Darwin")
""",
        """def announce(s: str) -> str:
    print("seen", s)
    return s
def use() -> str:
    return announce(P.system())
print(use() + OS())
for i in range(5):
    print(i, P.system())
if OS() == "Linux":
    print("linux branch")
elif OS() == "Windows":
    print("windows branch")
else:
    print("darwin branch")
""",
        """from socket import inet_ntoa as reverse
from os import getenv
print(OS(), reverse(b'abcd'), getenv('PY2RUST_PLATFORM_TEST', 'unset'))
print(P.system() if True else "other")
print(1 if OS() == P.system() else 0)
""",
        """from asyncio import run, sleep
async def platform_name() -> str:
    await sleep(0)
    return OS()
print(run(platform_name()), P.system())
""",
        """import platform
from platform import system as system
print(platform.system(), system(), OS())
P.system()
print("after")
""",
    ]
    bad = [
        "OS(1)", "OS(None)", "OS('linux')", "OS(name='Linux')",
        "OS(*[])", "OS(**{})", "P.system(0)", "P.system(foo=1)",
        "P.system(*[])", "P.system(**{})",
        "x=OS", "x=P.system", "P.machine()", "P.release()", "P.version()",
        "P.uname()", "P.platform()", "P.python_version()", "P.node()",
        "from platform import uname", "from platform import *",
        "from platform import system as print",
        "from platform import system as __builtins__",
        "import platform as len", "P=1", "OS=1",
        "def f(OS: int)->int: return OS",
    ]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"
        binary=path/("binary.exe" if os.name=="nt" else "binary")
        isolate=path/"isolated"; isolate.mkdir()
        total=0
        # Avoid any dependency on variables that claim to identify the OS.
        fake={"OS":"fictional", "OSTYPE":"fictional", "HOSTTYPE":"fictional",
              "PY2RUST_PLATFORM_TEST":"test value"}
        for code in fixtures:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path,extra=fake); checked(py)
            assert not py.stderr
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path,extra=fake))
            inp.unlink()
            rust=output.read_text()
            assert "std::env::consts::OS" in rust
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True,fake); checked(actual)
                assert actual.stdout==py.stdout,(code,actual.stdout,py.stdout)
                assert not actual.stderr
            total+=len(py.stdout)
        for statement in bad:
            inp.write_text(PREFIX+statement+"\n")
            for mode in ("stdout","new","old"):
                output.unlink(missing_ok=True)
                if mode=="old": output.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(output)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:3:" in conv.stderr,(statement,conv.stderr)
                if mode=="old": assert output.read_bytes()==b"// preserved\n"
                else: assert not output.exists()
        # Verify the pure mapping and unknown-target sentinel independent of
        # the host, without pretending to execute on a different operating system.
        native=(ROOT/"native/platform.rs").read_text()
        harness=path/"mapping.rs"
        harness.write_text("""mod py_rt {
    pub type Pos = (u32, u32);
    pub fn fail(_pos: Pos, message: &str) -> ! { panic!("{}", message) }
}
mod py_platform {
"""+native+"""
}
fn main() {
    for name in ["linux","windows","macos","android","freebsd","openbsd","ios","wasi","", "Linux","unknown"] {
        println!("{:?}",py_platform::os_name(name));
    }
    println!("{}",py_platform::system((1,1)));
}
""")
        expected=(
            'Some("Linux")\nSome("Windows")\nSome("Darwin")\n'+'None\n'*8+platform.system()+"\n"
        ).encode()
        for opt in ([],["-O"]):
            checked(run([RUSTC,"--edition=2021",*opt,str(harness),"-o",str(binary)],path))
            actual=run([str(binary)],isolate,True,fake); checked(actual)
            assert actual.stdout==expected,(actual.stdout,expected)
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections; 11 pure mapping vectors each mode; only current OS executed")

if __name__=="__main__":
    main()
