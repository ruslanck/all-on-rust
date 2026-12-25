#!/usr/bin/env python3
"""Compare the bounded native Text(str).plain subset to pinned Rich 15.0.0."""
import argparse
import hashlib
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WHEELS = {
    "rich-15.0.0-py3-none-any.whl": "33bd4ef74232fb73fe9279a257718407f169c09b78a87ad3d296f548e27de0bb",
    "markdown_it_py-4.0.0-py3-none-any.whl": "87327c59b172c5011896038353a81343b6754500a08cd7a4973bb48c6d578147",
    "pygments-2.19.2-py3-none-any.whl": "86540386c03d588bb81d44bc3928634ff26449851e99741617ecb9037ee5ec0b",
    "mdurl-0.1.2-py3-none-any.whl": "84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8",
}
PREFIX = "import rich.text\nimport rich.text as R\nfrom rich.text import Text as T\nfrom rich import text as Q\n"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-dir", type=Path, required=True)
    parser.add_argument("--converter", type=Path, default=ROOT/"py2rust.py")
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    assert sys.version_info[:3] == (3,12,16)
    reference = args.reference_dir.resolve()
    converter = args.converter.resolve()
    for name,digest in WHEELS.items():
        assert hashlib.sha256((reference/name).read_bytes()).hexdigest()==digest
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE")}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8",LC_ALL="C")
    refenv=env|{"PYTHONPATH":os.pathsep.join(str(reference/name) for name in WHEELS)}
    def run(cmd,cwd,environ=env):
        return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def ok(result):
        assert result.returncode==0,(result.args,result.stdout,result.stderr)
        return result

    # Synthetic texts only, including exact byte boundaries and control bytes.
    rng=random.Random(120)
    alphabet = ["a","Ж","😀","\x00","\x1b","\x07","\x08","\x0b","\x0c","\x0d","\n","\t","\u0301","\uffff","\U0010ffff"]
    edge=["","ascii","Привет","😀","a\0b","\x1b[0m","[bold]x[/bold]",
          "".join(chr(i) for i in range(256)), "\r\n\t","\u0301","\uffff","\U0010ffff",
          "x"*4095,"x"*4096,"Ж"*2048,"😀"*1024,"x"*4092+"😀","\r"*4096]
    fixtures=[PREFIX+"""def seen(x: str)->str:
    print('once')
    return x
text= 'hello\\r\\nworld'
print(T(seen(text)).plain)
print(R.Text(text).plain)
print(rich.text.Text('[bold]literal[/bold]').plain)
print(Q.Text('').plain)
value = T("a\\x07b").plain
print(value, len(value), value == "ab")
print(T(Q.Text("a\\x08b").plain).plain)
print(False and bool(T("x"*4097).plain))
""".replace('T("x"*4097).plain','T('+repr('x'*4097)+').plain')]
    names=["T","R.Text","rich.text.Text","Q.Text"]
    for batch in [edge]+[[ ''.join(rng.choice(alphabet) for _ in range(rng.randrange(0,160))) for _ in range(75)] for _ in range(8)]:
        fixtures.append(PREFIX+"".join(f"print({names[i%4]}({value!r}).plain,end='')\n" for i,value in enumerate(batch)))
    bad=[
        "T().plain","T(text='a').plain","T('a','red').plain","T('a',style='red').plain",
        "T('a',spans=[]).plain","T('a',end='').plain","T('a',**{}).plain","T(*['a']).plain",
        "T(1).plain","T(1.0).plain","T(None).plain","T(True).plain","T(b'a').plain","T([1]).plain",
        "T('a')","x=T('a')","x=T","x=rich.text.Text","x=R","T('a').markup","T('a').spans",
        "T('a').plain='b'","T('a').plain()","T.from_markup('a').plain","T.from_ansi('a').plain",
        "Q.Console()","from rich.text import *","from rich.text import Span","from rich import Console",
        "from rich.text import Text as print","import rich.text as __annotations__",
        "T(open('MUST_NOT_EXIST','w')).plain",
    ]
    counts={"runs":0,"stdout":0,"atomic":0,"runtime":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="rich-reference-") as tmp:
        root=Path(tmp)
        ok(run([sys.executable,"-S","-c","from importlib.metadata import version; from rich.text import Text; assert [version(n) for n in ('rich','markdown-it-py','pygments','mdurl')]==['15.0.0','4.0.0','2.19.2','0.1.2']"],root,refenv))
        def paths(n,source):
            d=root/str(n);d.mkdir();path=d/"fixture.py";path.write_text(source)
            return d,path
        for i,source in enumerate(fixtures):
            d,path=paths(i,source);rs=d/"code.rs"
            ok(run([sys.executable,converter,path,"-o",rs],d))
            original=ok(run([sys.executable,"-S",path],d,refenv))
            assert not original.stderr
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=ok(run([exe],d,env|{"PATH":""}))
                assert (got.stdout,got.stderr)==(original.stdout,b""),(i,mode,got.stdout[:100],original.stdout[:100])
                counts["runs"]+=1;counts["stdout"]+=len(got.stdout)
        for i,statement in enumerate(bad):
            d,path=paths("bad"+str(i),PREFIX+statement+"\n");rs=d/"code.rs"
            got=run([sys.executable,converter,path],d)
            assert got.returncode!=0 and not got.stdout and b"error:" in got.stderr, (statement,got)
            got=run([sys.executable,converter,path,"-o",rs],d)
            assert got.returncode!=0 and not rs.exists() and not (d/"MUST_NOT_EXIST").exists()
            rs.write_bytes(b"old")
            got=run([sys.executable,converter,path,"-o",rs],d)
            assert got.returncode!=0 and rs.read_bytes()==b"old" and not (d/"MUST_NOT_EXIST").exists()
            counts["atomic"]+=3
        for i,text in enumerate(("x"*4097,"Ж"*2049,"😀"*1025,"\r"*4097)):
            d,path=paths("err"+str(i),PREFIX+f"text={text!r}\nprint('before')\nprint(T(text).plain)\n")
            rs=d/"code.rs";ok(run([sys.executable,converter,path,"-o",rs],d))
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=run([exe],d,env|{"PATH":""})
                assert got.returncode!=0 and got.stdout==b"before\n"
                assert b"ValueError: outside supported rich 4096-byte text subset" in got.stderr
                assert b"fixture.py:7:" in got.stderr,(i,got.stderr)
                counts["runtime"]+=1
        for i,(source,used) in enumerate((("print(1)\n",False),("import rich.text\nprint(1)\n",False),
                                         (PREFIX+"print(T('a').plain)\n",True))):
            d,path=paths("unused"+str(i),source);got=ok(run([sys.executable,converter,path],d))
            assert (b"mod py_rich {" in got.stdout)==used
            counts["unused"]+=1
    print(counts,f"{len(edge)} exact boundaries/text cases, 600 randomized operations; exact CPython output from real debug/optimized Rust")

if __name__=="__main__":
    main()
