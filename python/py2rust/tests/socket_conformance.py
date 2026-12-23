#!/usr/bin/env python3
"""Offline IPv4 conversion: compare only the canonical subset with CPython."""
import os
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import socket as S\nfrom socket import inet_aton as A, inet_ntoa as N\n"

def run(args, cwd, native=False):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    if native:
        env["PATH"] = ""
    return sp.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)

def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace")[-2000:])

def main():
    assert sys.version_info[:3] == (3, 12, 16)
    rng = random.Random(82)
    fixtures = [
        """import socket
from socket import inet_aton, inet_ntoa
def word(s: str) -> str:
    print("str", s)
    return s
def data(b: bytes) -> bytes:
    print("bytes", b)
    return b
x=inet_aton(word("192.0.2.255"))
y=x
print(x,y[0],x[-1],len(x),bool(x),N(data(y)))
print(socket.inet_ntoa(A("0.0.0.0")))
print(S.inet_ntoa(socket.inet_aton("255.255.255.255")))
print(False and bool(N(b"")), True or bool(A("bad")))
print(A("1.2.3.4") == A("1.2.3.4"), A("1.2.3.4") != A("4.3.2.1"))
""",
        """def convert(word: str) -> bytes:
    return S.inet_aton(word)
def reverse(b: bytes) -> str:
    return S.inet_ntoa(b)
prefix="127."
suffix="0.0.1"
x=convert(prefix+suffix)
print(x,reverse(x))
for i in range(10):
    print(reverse(convert(str(i)+".128.255."+str(255-i))))
print((A("1.2.3.4") if True else A("bad")))
print(N(A("10.101.200.9")),N(b"\\x00\\x00\\x00\\x00"))
""",
    ]
    edges=[0,1,9,10,99,100,127,128,199,200,249,250,254,255]
    vectors=[bytes([i,j,k,l]) for i,j,k,l in zip(edges,edges[3:]+edges[:3],reversed(edges),edges[5:]+edges[:5])]
    vectors += [bytes(rng.randrange(256) for _ in range(4)) for _ in range(128)]
    for start in range(0,len(vectors),24):
        statements=[]
        for b in vectors[start:start+24]:
            s=".".join(map(str,b))
            statements.append(f"print(A({s!r}), N({b!r}), N(A({s!r})), A(N({b!r})))")
        fixtures.append("\n".join(statements)+"\n")
    bad = [
        "A()", "A('1.2.3.4',1)", "A(*['1.2.3.4'])", "A(address='1.2.3.4')", "A(**{})",
        "A(b'1.2.3.4')", "A(1)", "A(True)", "A(2.0)", "A(None)", "A([])",
        "N()", "N(b'abcd',b'abcd')", "N(*[b'abcd'])", "N(packed=b'abcd')", "N(**{})",
        "N('abcd')", "N(1)", "N(True)", "N(2.0)", "N(None)", "N([1,2,3,4])",
        "x=A", "x=N", "S.socket()", "S.inet_pton(1,'::')", "S.inet_ntop(1,b'1234')",
        "S.gethostbyname('example.invalid')", "S.AF_INET", "S.create_connection(('example.invalid',1))",
        "from socket import socket", "from socket import AF_INET", "from socket import *",
        "from socket import inet_aton as print", "from socket import inet_ntoa as __builtins__",
        "import socket as len", "A=1", "S=1", "def f(A: int)->int: return A",
    ]
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; output=path/"case.rs"; binary=path/"binary"
        isolate=path/"isolated"; isolate.mkdir()
        total=0
        for code in fixtures:
            inp.write_text(PREFIX+code)
            py=run([sys.executable,str(inp)],path); checked(py)
            assert not py.stderr
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True); checked(actual)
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
        invalid=b"illegal IP address string passed to inet_aton"
        legacy=b"subset requires four canonical decimal ASCII octets"
        null=b"ValueError: embedded null character"
        wrong=b"packed IP wrong length for inet_ntoa"
        errors=[
            ("print(A('256.0.0.1'))",invalid,invalid),
            ("print(A('1.2.3.-1'))",invalid,invalid),
            ("print(A('１.2.3.4'))",invalid,invalid),
            ("print(A('1.2.3.4\\x00'))",null,null),
            ("print(A('127.1'))",legacy,None),
            ("print(A('01.2.3.4'))",legacy,None),
            ("print(A('0x1.2.3.4'))",legacy,None),
            ("print(A('1.2.3.4 '))",legacy,None),
            ("print(N(b''))",wrong,wrong),
            ("print(N(b'abcde'))",wrong,wrong),
        ]
        for code,kind,oracle in errors:
            inp.write_text(PREFIX+"print('prefix')\n"+code+"\n")
            py=run([sys.executable,str(inp)],path)
            assert py.stdout.startswith(b"prefix\n")
            if oracle is None:
                # These spellings are historically accepted on Linux. We
                # intentionally reject them, without invoking platform sockets.
                checked(py)
            else:
                assert py.stdout==b"prefix\n" and py.returncode and oracle in py.stderr,(code,py.stderr)
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(output)],path))
            inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(output),"-o",str(binary)],path))
                rs=run([str(binary)],isolate,True)
                assert rs.returncode==1 and rs.stdout==b"prefix\n" and kind in rs.stderr and b"case.py:4:" in rs.stderr,(code,rs.stderr)
        print(f"{len(fixtures)} actual CLI fixtures, {total} stdout bytes each debug/-O, {len(bad)*3} atomic rejections, {len(errors)*2} runtime failures")

if __name__=="__main__":
    main()
