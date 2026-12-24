#!/usr/bin/env python3
"""Offline CPython vs generated Rust gettext.NullTranslations direct methods."""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import gettext as G\nfrom gettext import NullTranslations as N\n"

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
    fixtures = [
        """import gettext
from gettext import NullTranslations
print(G.NullTranslations().gettext("hello"))
print(N().gettext("Привет"), gettext.NullTranslations().gettext("中国語☎"))
print(len(NullTranslations().gettext("")), bool(N().gettext("")))
name: str = N().gettext("quoted \\"x\\"")
print(name, N().gettext(name + "!"), N().gettext(name) == name)
""",
        """def announce(s: str) -> str:
    print("str", s)
    return s
def number(n: int) -> int:
    print("number", n)
    return n
def test(n: int) -> str:
    return N().ngettext(announce("one"), announce("many"), number(n))
print(test(1))
print(test(-2))
print(test(0))
for i in range(-10, 11):
    print(i, G.NullTranslations().ngettext("единица", "другие", i))
""",
        """print(N().ngettext("one", "many", -170141183460469231731687303715884105728))
print(N().ngettext("one", "many", 170141183460469231731687303715884105727))
print(N().ngettext("", "nonempty", 1))
print(N().ngettext("nonempty", "", 0))
print(N().gettext("a\\x00b\\n\\t"))
""",
        """def pick(s: str, p: str, n: int) -> str:
    return N().ngettext(N().gettext(s), N().gettext(p), n)
i = 0
print(False and bool(pick("x","y",1//i)))
print(True or bool(G.NullTranslations().ngettext("x","y",1//i)))
print(pick("sun","suns", 1), pick("moon","moons",2))
print(N().gettext("nested") if True else pick("x","y",1//i))
""",
        """from platform import system
from socket import inet_ntoa
from asyncio import sleep, run
async def software() -> str:
    await sleep(0)
    return N().gettext(system()) + " " + G.NullTranslations().ngettext("address", "addresses", 2)
print(run(software()), inet_ntoa(b'abcd'))
N().gettext("unused")
print("after")
""",
    ]
    bad = [
        "x=N()", "N()", "N(None).gettext('a')", "N(fp=None).gettext('a')",
        "N(*[]).gettext('a')", "N(**{}).gettext('a')", "N().gettext()", "N().gettext(1)",
        "N().gettext(True)", "N().gettext(b'a')", "N().gettext(None)",
        "N().gettext('a','b')", "N().gettext(message='a')", "N().gettext(*['a'])",
        "N().gettext(**{})", "x=N().gettext", "N().ngettext('a','b')",
        "N().ngettext('a','b',True)", "N().ngettext('a','b',1.0)",
        "N().ngettext('a','b',None)", "N().ngettext(1,'b',1)", "N().ngettext('a',1,1)",
        "N().ngettext('a','b',n=1)", "N().ngettext('a','b',* [1])",
        "N().ngettext('a','b',1,2)", "G.gettext('a')", "G.ngettext('a','b',1)",
        "N().add_fallback(N())", "N().install()", "N().info()", "N().pgettext('a','b')",
        "from gettext import translation", "from gettext import *",
        "from gettext import NullTranslations as print", "import gettext as __builtins__",
        "N=1", "G=1", "def f(N:int)->int: return N",
    ]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"
        binary=path/("binary.exe" if os.name=="nt" else "binary")
        isolate=path/"isolated"; isolate.mkdir()
        total=0
        env={"LANGUAGE":"xx", "LC_ALL":"C", "LANG":"C", "PYTHONUTF8":"1"}
        for code in fixtures:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path,extra=env); checked(py)
            assert not py.stderr
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path,extra=env))
            inp.unlink()
            rust=output.read_text()
            assert "mod py_gettext {" in rust
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True,env); checked(actual)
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
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections")
if __name__=="__main__":
    main()
