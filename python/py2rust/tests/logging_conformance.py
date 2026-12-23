"""Offline CPython 3.12.16 logging default StreamHandler/lastResort oracle."""
import argparse
import os
from pathlib import Path
import random
import shutil
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENV = {"LC_ALL": "C.UTF-8", "PYTHONIOENCODING":"utf-8", "PATH":""}

def rust_str(value):
    return '"' + ''.join({'\\':'\\\\','"':'\\"','\n':'\\n','\r':'\\r','\t':'\\t'}.get(c,
        c if c.isprintable() else f'\\u{{{ord(c):x}}}') for c in value) + '"'

def compare(py, rs):
    assert (py.returncode,py.stdout,py.stderr)==(rs.returncode,rs.stdout,rs.stderr), (
        py.returncode,rs.returncode,py.stdout[-100:],rs.stdout[-100:],py.stderr[-500:],rs.stderr[-500:])

def run(argv, cwd):
    return sp.run(argv,cwd=cwd,env=ENV,capture_output=True,timeout=60)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    if sys.implementation.name!="cpython" or sys.version_info[:3]!=(3,12,16) or not sys.platform.startswith("linux"):
        parser.error("reference requires CPython 3.12.16 on Linux")
    rustc = shutil.which(args.rustc)
    if not rustc: parser.error("rustc not found")
    rng = random.Random(662026)
    names = ["n", "N", "_", "-", "0", "x"*64]+[f"logger_{i}" for i in range(250)]
    assert len(set(names)) == 256
    strings = ["", "a\n", "\0", "a\r\n\t", "%s %r %%", "Кузя 😀", "e\u0301", "\u2028\u2029"]
    strings += ["".join(rng.choice("a0%\\\"'\t\n\r\0😀éЖ") for _ in range(rng.randrange(32))) for _ in range(128)]
    with tempfile.TemporaryDirectory(prefix="aor-logging-") as tmp:
        folder=Path(tmp); empty=folder/"run";empty.mkdir()
        oracle=folder/"oracle.py";native=folder/"native.rs"
        py=["import logging", "handlers=[logging.StreamHandler() for _ in range(256)]"]
        rs=[r'''mod py_rt { pub type Pos=(usize,usize); pub fn fail(pos:Pos,msg:&str)->! {
    eprintln!("native:{}:{}: runtime error: {}",pos.0,pos.1,msg);std::process::exit(1)
} }''',"#[path="+rust_str(str(ROOT/"native/logging.rs"))+"] mod py_logging;",
            "use py_logging::{Logger,Handler}; fn main(){",
            "let handlers: Vec<Handler>=(0..256).map(|_| Handler::new()).collect();"]
        ops=0
        def get(name):
            nonlocal ops
            ops+=1
            py.append(f"logger=logging.getLogger({name!r})")
            rs.append(f"let logger=Logger::get({rust_str(name)},(1,1));")
        def add(i):
            nonlocal ops
            ops+=1
            py.append(f"logger.addHandler(handlers[{i}])")
            rs.append(f"logger.add_handler(handlers[{i}].clone(),(1,1));")
        def warning(message):
            nonlocal ops
            ops+=1
            py.append(f"logger.warning({message!r})")
            rs.append(f"logger.warning({rust_str(message)},(1,1));")
        for name in names:
            get(name)
            warning(rng.choice(strings))
        for _ in range(850):
            get(rng.choice(names[:16]))
            for i in range(rng.randrange(4)):
                add(rng.randrange(24))
            warning(rng.choice(strings))
        # Exact boundary; duplicates do not consume additional handler capacity.
        get(names[-1])
        for i in range(256): add(i)
        add(0);add(255); warning("boundary")
        # No handlers on this independently named logger.
        get(names[-2]); warning("😀"*16384)
        rs.append("}")
        oracle.write_text("\n".join(py)+"\n",encoding="utf-8")
        native.write_text("\n".join(rs)+"\n",encoding="utf-8")
        expected=run([sys.executable,"-I","-X","utf8",oracle],empty)
        assert expected.returncode==0
        for opt in ([],["-O"]):
            exe=folder/"native"
            sp.run([rustc,"--edition=2021",*opt,native,"-o",exe],check=True)
            compare(expected,run([exe],empty))

        # Actual compiler entry point, with aliases, repeated name lookup,
        # mutable shared state across local function scopes, and unrelated
        # operations on strings. No user Python is executed here.
        cli=folder/"cli.py";translated=folder/"cli.rs"
        cli.write_text("import logging as L\nfrom logging import getLogger as G, StreamHandler as H\n"
            "def run(i: int) -> str:\n"
            "    p=G('demo')\n    h=H()\n    p.addHandler(h)\n"
            "    p.addHandler(h)\n    p.warning('value %s '+str(i))\n    return 'done'\n"
            "h=H()\na=G('demo')\nb=L.getLogger('demo')\nb.addHandler(h)\na.addHandler(h)\n"
            "print(bool(h), bool(a))\nprint(run(1))\nprint(run(2))\n"
            "a.warning('Привет 😀')\nG('empty').warning('')\n",encoding="utf-8")
        sp.run([sys.executable,"-I",ROOT/"py2rust.py",cli,"-o",translated],check=True)
        py_cli=run([sys.executable,"-I","-X","utf8",cli],empty)
        assert py_cli.returncode==0
        for opt in ([],["-O"]):
            exe=folder/"cli"
            sp.run([rustc,"--edition=2021",*opt,translated,"-o",exe],check=True)
            compare(py_cli,run([exe],empty))

        for source,line,token in (
            ("from logging import getLogger as G, StreamHandler as H\n"+
             "".join(f"G('name{i}')\n" for i in range(257)),258,b"256 distinct logger names"),
            ("from logging import getLogger as G, StreamHandler as H\na=G('demo')\n"
             "for i in range(257):\n    a.addHandler(H())\n",4,b"256 distinct handlers"),
            ("from logging import getLogger as G\nG('demo').warning("+
             repr("😀"*16384+"x")+")\n",2,b"65536 UTF-8 bytes"),
        ):
            cli.write_text(source,encoding="utf-8")
            sp.run([sys.executable,"-I",ROOT/"py2rust.py",cli,"-o",translated],check=True)
            for opt in ([],["-O"]):
                exe=folder/"cli"
                sp.run([rustc,"--edition=2021",*opt,translated,"-o",exe],check=True)
                bad=run([exe],empty)
                assert bad.returncode==1 and not bad.stdout and token in bad.stderr and f"cli.py:{line}:".encode() in bad.stderr,bad.stderr
    print(f"{ops} native state/record operations, {len(expected.stderr)} exact stderr bytes, 2 real CLI parity runs, 3 bound rejections each debug/optimized.")
if __name__=="__main__":main()
