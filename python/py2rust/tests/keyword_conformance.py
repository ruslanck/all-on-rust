#!/usr/bin/env python3
"""Compare native keyword predicates with pinned CPython 3.12.16 on synthetic strings."""
import keyword
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")

def run(args, cwd, native=False):
    return sp.run(args, cwd=cwd, capture_output=True, timeout=120,
                  env=os.environ | ({"PATH": ""} if native else {}))

def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace"))

def main():
    assert sys.version_info[:3] == (3,12,16), sys.version
    assert len(keyword.kwlist) == 35 and len(keyword.softkwlist) == 4
    words = keyword.kwlist + keyword.softkwlist
    samples = list(words)
    for word in words:
        samples.extend((word.upper(), word.lower(), word.title(), word+"_", "_"+word,
                        word+" ", " "+word, word+"\0", "\n"+word, "é"+word,
                        word[:-1], word+"\u200b"))
    samples.extend(["", "print", "self", "type", "match", "case", "_",
                    "ｉｆ", "ｍａｔｃｈ", "іf", "if\u0301", "никто", "你好", "🐍",
                    "if"+"x"*65536, "🐍"*1024, "\0", "\t", "\r\n"])
    rng = random.Random(71)
    chars = "abcdefghijklmnopqrstuvwxyz_0123456789éй漢🐍\u0301\0\n"
    for _ in range(512):
        samples.append("".join(rng.choice(chars) for _ in range(rng.randrange(0,40))))
    imports = ("import keyword as K\nfrom keyword import iskeyword as H,issoftkeyword as S\n"
               "def identity(s: str) -> str:\n    return s\n"
               "def inspect(s: str) -> bool:\n"
               "    print(H(s), K.issoftkeyword(s), S(s), K.iskeyword(s))\n"
               "    return H(s) or S(s)\n")
    rejects = [
        "H()", "S('x','y')", "H(s='if')", "S(*['type'])", "H(**{})",
        "H(1)", "S(True)", "S(1.0)", "S(1j)", "S(b'type')", "H(None)", "H([1])",
        "print(H)", "print(K.kwlist)", "print(K.softkwlist)", "K.other('if')",
        "K.iskeyword=1", "K.kwlist=[]", "K.kwlist.append('x')",
        "from keyword import kwlist", "from keyword import softkwlist",
        "from keyword import *", "import keyword as print", "from keyword import iskeyword as bool",
        "H=3", "del K", "K.iskeyword('a', 'b')", "S(x='a')", "H((1,2))",
    ]
    total_bytes = 0
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"test.py"; output=path/"test.rs"; binary=path/"binary"
        for start in range(0,len(samples),64):
            code=imports
            for s in samples[start:start+64]:
                code += f"word = identity({s!r})\nprint(inspect(word))\n"
            inp.write_text(code, encoding="utf-8")
            ref=run([sys.executable,"-I","-X","utf8",inp],path); checked(ref)
            checked(run([sys.executable,ROOT/"py2rust.py",inp,"-o",output],path))
            for mode in [[], ["-O"]]:
                checked(run([RUSTC,"--edition=2021",*mode,output,"-o",binary],path))
                actual=run([binary],path,native=True)
                assert (actual.returncode,actual.stdout,actual.stderr)==(ref.returncode,ref.stdout,ref.stderr)
            total_bytes += len(ref.stdout)
        for statement in rejects:
            inp.write_text("import keyword as K\nfrom keyword import iskeyword as H,issoftkeyword as S\n"+statement+"\n",encoding="utf-8")
            sentinel=path/"sentinel.rs"; sentinel.write_bytes(b"keep")
            new=path/"new.rs"
            for args in ([],["-o",new],["-o",sentinel]):
                out=run([sys.executable,ROOT/"py2rust.py",inp,*args],path)
                assert out.returncode and b"error:" in out.stderr and not out.stdout, (statement,out.stderr)
                assert sentinel.read_bytes()==b"keep" and not new.exists()
    print(f"{len(samples)} strings, {total_bytes} exact stdout bytes each debug/-O, {len(rejects)} rejected forms in 3 atomic modes")

if __name__=="__main__":
    main()
