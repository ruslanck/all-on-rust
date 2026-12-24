#!/usr/bin/env python3
"""Offline CPython 3.12.16 fixed C locale field projections vs generated Rust."""
import locale
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import locale as L\nfrom locale import localeconv as C\n"

FIELDS = {
    "decimal_point": ".", "thousands_sep": "", "int_curr_symbol": "",
    "currency_symbol": "", "mon_decimal_point": "", "mon_thousands_sep": "",
    "positive_sign": "", "negative_sign": "",
    "grouping": [], "mon_grouping": [],
    "int_frac_digits": 127, "frac_digits": 127, "p_cs_precedes": 127,
    "p_sep_by_space": 127, "n_cs_precedes": 127, "n_sep_by_space": 127,
    "p_sign_posn": 127, "n_sign_posn": 127,
}
C_ENV = {"LC_ALL": "C", "LANG": "C", "LANGUAGE": "C", "PYTHONUTF8": "1"}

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
    locale.setlocale(locale.LC_ALL, "C")
    assert locale.CHAR_MAX == 127
    oracle = locale.localeconv()
    assert oracle == FIELDS and all(type(oracle[k]) is type(v) for k,v in FIELDS.items())
    fixture = "import locale\nfrom locale import localeconv\n"
    for i, key in enumerate(FIELDS):
        name = ["L.localeconv", "C", "locale.localeconv", "localeconv"][i % 4]
        fixture += f"print({name}()[{key!r}])\n"
    fixtures = [
        fixture,
        """from heapq import heappush
a = C()["grouping"]
alias = a
b = C()["mon_grouping"]
heappush(alias, 3)
heappush(a, 1)
print(a, alias, b, C()["grouping"], L.localeconv()["mon_grouping"])
print(len(b), bool(b), bool(a), a[0])
""",
        """def point() -> str:
    return C()["decimal_point"]
def digits() -> int:
    return C()["frac_digits"]
print(point() + "5", digits()+1, L.localeconv()["mon_grouping"])
for n in range(3):
    print(n, C()["p_sign_posn"], len(C()["grouping"]))
print(False and bool(C()["grouping"]), True or bool(C()["thousands_sep"]))
""",
        """from gettext import NullTranslations
from platform import system
from asyncio import sleep, run
async def name() -> str:
    await sleep(0)
    return NullTranslations().gettext(system()) + C()["decimal_point"]
print(run(name()), L.localeconv()["n_sign_posn"])
C()["grouping"]
print("after")
""",
    ]
    bad = [
        "C()", "x=C()", "C(None)['decimal_point']", "C(*[])['decimal_point']",
        "C(**{})['decimal_point']", "C(x=1)['decimal_point']", "C()[1]",
        "C()[True]", "C()[b'decimal_point']", "C()['unknown']", "C()[:]",
        "C()['decimal'+'_point']", "C()[('decimal_point',)]", "C().get('decimal_point')",
        "C().items()", "C()['decimal_point']='x'", "C()['decimal_point']+=1",
        "del C()['grouping']", "C()['decimal_point'].missing", "x=C", "x=L.localeconv",
        "L.setlocale(1,'C')", "L.getlocale()", "L.CHAR_MAX", "from locale import CHAR_MAX",
        "from locale import setlocale", "from locale import *",
        "from locale import localeconv as print", "C=1", "L=1",
        "def f(C:int)->int: return C",
    ]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"
        binary=path/("binary.exe" if os.name=="nt" else "binary")
        isolate=path/"isolated"; isolate.mkdir()
        total=0
        for code in fixtures:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path,extra=C_ENV); checked(py)
            assert not py.stderr
            for trans_env in (C_ENV, {"LC_ALL": "unavailable_locale", "LANG": "xx", "LANGUAGE": "yy", "PYTHONUTF8":"1"}):
                checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path,extra=trans_env))
                rust=output.read_bytes()
                if trans_env == C_ENV:
                    reference=rust
                else:
                    assert rust == reference
            inp.unlink()
            assert b"mod py_locale {" in rust
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                for env in (C_ENV, {"LC_ALL":"not_a_locale","LANG":"not_a_locale","LANGUAGE":"xx"}):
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
        print(f"{len(fixtures)} actual CLI fixtures, all {len(FIELDS)} fields, {total} stdout bytes each debug/-O under two environment sets, {len(bad)*3} atomic rejections")
if __name__=="__main__":
    main()
