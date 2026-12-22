"""Offline POSIX lexical differential checks, CPython 3.12.16 and standalone Rust."""
import argparse
from itertools import product
import os
from pathlib import Path
import posixpath
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r"""
mod adapter {
%ADAPTER%
}
fn decode(s: &str) -> String {
    String::from_utf8((0..s.len()).step_by(2).map(|i|
        u8::from_str_radix(&s[i..i+2],16).unwrap()).collect()).unwrap()
}
fn hex(s: &str) -> String {
    use std::fmt::Write;
    let mut out = String::new();
    for b in s.bytes() { write!(&mut out,"{b:02x}").unwrap(); }
    out
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut fields = line.split('\t');
        let n = fields.next().unwrap().parse::<usize>().unwrap();
        let args = fields.map(decode).collect::<Vec<_>>();
        assert_eq!(args.len(), n);
        let args = args.iter().map(String::as_str).collect::<Vec<_>>();
        let joined = adapter::join(&args);
        let mut originals = String::new();
        for arg in &args {
            originals += &hex(&adapter::basename(arg));
            originals.push(';');
        }
        writeln!(output,"{}\t{}\t{}", hex(&joined),
                 hex(&adapter::basename(&joined)), originals).unwrap();
    }
}
"""


def expected(args):
    joined = posixpath.join(*args)
    hexstr = lambda s: s.encode("utf-8").hex()
    return "\t".join((hexstr(joined), hexstr(posixpath.basename(joined)),
                      "".join(hexstr(posixpath.basename(s))+";" for s in args)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if not __debug__ or sys.implementation.name != "cpython" or sys.version_info[:3] != (3,12,16):
        parser.error("use the pinned CPython 3.12.16 reference without -O")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = opts.converter.resolve()
    rustc = Path(rustc).resolve()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
    rng = random.Random(48)
    edges = [("",), ("", ""), ("", "b"), ("a", ""), ("a", "", ""),
             ("/",), ("//",), ("///",), ("////",), ("//foo",), ("//./",),
             ("a", "/b", "", "c"), ("/a", "//", "b"), ("a", "///b", "c"),
             ("a", "b", "."), ("a", "", "./", ".."), ("", "", ""),
             ("a//b",), ("a/./b",), ("a/../",), ("a.b.",), ("a", "b/"),
             ("你好/.秘密/é.tar",), ("🦆/\u200b/\ufeff/?.",),
             ("a\\b/'/\"/'\"/x",), ("\x00/\x7f/\n/\t/\r",),
             ("C:\\folder/file",), ("//a", "b", "c", ".", "..", "d", "", "z"),
             ("a"*65536,), ("é"*32768,), ("a"*32768, "b"*32768),
             ("a"*65536, "/reset"), ("a"*32768, "b"*32768, "")]
    samples = list(edges)
    atoms = ["", "a", ".", "..", "/", "//", "///", "a.", ".a", "a..", ".a.b",
             "a/b", "a//b", "a/./b", "..a", "a/../", "/x", "//x", "///x",
             "\x00", "\\", "a\\b", "🦆", "\u200b", "'", '"', "'\""]
    samples += list(product(atoms, repeat=2))
    samples += list(product(atoms[:19], repeat=3))
    for n in range(6):
        samples.extend(("".join(chars),) for chars in product("a./",repeat=n))
    for ch in map(chr,range(128)):
        samples.extend([(ch,), (f"//x/{ch}.a",), ("a",ch+"./b")])
    for i in [*range(0x10000), *[rng.randrange(0x110000) for _ in range(20000)]]:
        if 0xD800 <= i <= 0xDFFF: continue
        ch = chr(i)
        samples.append(("a/"+ch, "//"+ch, ch+"/"))
    for _ in range(10000):
        samples.append(tuple(rng.choice(atoms) for _ in range(rng.randrange(1,9))))
    snap = ("\n".join("\t".join([str(len(a)),*(s.encode().hex() for s in a)])
                      for a in samples)+"\n").encode()
    oracle = ("\n".join(map(expected,samples))+"\n").encode()

    imports = ("import posixpath, math\nimport posixpath as PP\n"
               "from posixpath import join, join as J, basename, basename as B\n")
    script = imports + ("def echo(x: str) -> str:\n"
                        "    print(x)\n"
                        "    return x\n"
                        "a='abc'\nb='é'+'🦆'\n"
                        "p=J(a,b,'../')\n"
                        "print(p, len(p), bool(p), B(p), p+'!')\n"
                        "print(J(a=b),B(p='a/b'), PP.basename('/a/'), math.sqrt(4.0))\n"
                        "print(J(echo('a'),echo('/b'),echo('c')))\n"
                        "print(B(echo('a/b')),J(J('x',b),B('p/z')),f'{p}')\n")
    joins = ["posixpath.join", "PP.join", "join", "J"]
    basenames = ["posixpath.basename", "PP.basename", "basename", "B"]
    selected = edges + rng.sample([a for a in samples if sum(map(len,a))<256],220)
    for i,args in enumerate(selected):
        call = joins[i%len(joins)] + "(" + ", ".join(map(repr,args)) + ")"
        bcall = basenames[i%len(basenames)] + "(" + repr(args[-1]) + ")"
        script += f"print({call}, {bcall}, B({call}))\n"

    rejects = ["J()", "J(2)", "J('a', b'b')", "J('x', None)", "J(a='x', p='y')",
               "J('x', a='y')", "J(p='x')", "J(*['a'])", "J(**{'a':'x'})",
               "J('1','2','3','4','5','6','7','8','9')",r"J('\ud800')",
               "B()", "B('a','b')", "B(1)", "B(b'a')", "B(p='a', q='b')",
               "B('a',p='b')", "B(x='a')", "B(*['a'])", "B(**{'p':'x'})",
               "PP.normpath('abc')", "PP.exists('a')", "PP.abspath('x')",
               "PP.join('a', PP)", "B(True)"]
    native = converter.with_name("native")
    probe = HARNESS.replace("%ADAPTER%",(native/"posixpath.rs").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-posixpath-conf-") as directory:
        path = Path(directory)
        py, rs, exe = (path/x for x in ("case.py","program.rs","program"))
        def translate(source, *, rejects=False):
            py.write_text(source, encoding="utf-8")
            p = subprocess.run([sys.executable,"-I",str(converter),str(py),"-o",str(rs)],
                               cwd=path,env=env,capture_output=True,check=not rejects,timeout=60)
            py.unlink()
            return p
        def run(flags, *, data=None):
            subprocess.run([str(rustc),"--edition=2021",*flags,str(rs),"-o",str(exe)],
                           cwd=path,env=env,check=True,timeout=90)
            p = subprocess.run([str(exe)],cwd=path,input=data,capture_output=True,
                               env=env|{"PATH":""},timeout=60)
            exe.unlink()
            return p
        for expression in rejects:
            source = imports + f"print({expression})\n"
            prior = b"// sentinel: must not be overwritten\n"
            rs.write_bytes(prior)
            p = translate(source,rejects=True)
            assert p.returncode != 0 and not p.stdout and rs.read_bytes()==prior,p
            assert b"case.py:4:" in p.stderr,p
            rs.unlink()
            p = translate(source,rejects=True)
            assert p.returncode != 0 and not p.stdout and not rs.exists(),p

        py.write_text(script, encoding="utf-8")
        ref = subprocess.run([sys.executable,"-I",str(py)],cwd=path,env=env,
                             capture_output=True,check=True,timeout=30)
        py.unlink()
        for tag, flags in (("debug",[]),("optimized",["-O"])):
            translate(script)
            actual = run(flags)
            assert actual.returncode==0 and not actual.stderr and actual.stdout==ref.stdout,actual
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags,data=snap)
            if actual.stdout != oracle:
                for a,want,got in zip(samples,oracle.splitlines(),actual.stdout.splitlines()):
                    if want!=got: raise AssertionError((a,want,got))
            assert actual.returncode==0 and not actual.stderr and actual.stdout==oracle
            print(f"{tag}: {len(selected)+4} CLI print calls, "
                  f"{len(samples)} native samples match CPython 3.12.16; {len(rejects)} atomic rejects")


if __name__=="__main__":
    main()
