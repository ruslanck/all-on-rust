"""Offline lexical PurePosixPath comparison, CPython 3.12.16 and standalone Rust."""
import argparse
from itertools import product
import os
from pathlib import Path, PurePosixPath
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = """mod py_rt {
    pub type Pos = (usize, usize);
    pub fn fail(_pos: Pos, message: &str) -> ! { panic!("{message}"); }
}
mod adapter {
%ADAPTER%
mod data {
%DATA%
}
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
        let mut fields = line.split('\\t');
        let n = fields.next().unwrap().parse::<usize>().unwrap();
        let args = fields.map(decode).collect::<Vec<_>>();
        assert_eq!(args.len(), n);
        let args = args.iter().map(String::as_str).collect::<Vec<_>>();
        let parts = adapter::parts(&args);
        let mut cells = String::new();
        for i in 0..parts.len() {
            cells += &hex(&parts.at(i,(0,0)));
            cells.push(';');
            cells += &hex(&parts.at(i-parts.len(),(0,0)));
            cells.push(';');
        }
        writeln!(output,"{}\\t{}\\t{}\\t{}\\t{}",
            hex(&adapter::name(&args)),hex(&adapter::suffix(&args)),
            hex(&parts.text()),parts.len(),cells).unwrap();
    }
}
"""


def expected(args):
    p = PurePosixPath(*args)
    hexstr = lambda s: s.encode("utf-8").hex()
    cells = "".join(hexstr(p.parts[i])+";"+hexstr(p.parts[i-len(p.parts)])+";"
                    for i in range(len(p.parts)))
    return "\t".join((hexstr(p.name),hexstr(p.suffix),hexstr(repr(p.parts)),
                      str(len(p.parts)),cells))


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
    rng = random.Random(47)
    edges = [(), ("",), (".",), ("..",), ("...",), ("/",), ("//",), ("///",),
             ("////",), ("//foo",), ("//./",), ("//../",), ("a/./b",),("a/..",),
             ("a", "/b", "", "c"), ("/a", "//", "b"), ("a", "///b", "c"),
             ("a", "b", "."), ("a", "", "./", ".."), ("", "", ""),
             (".hidden",), ("..hidden",), ("a..b",), ("a.",), ("a.b.",),
             ("a.b.c",), ("你好/.秘密/é.tar",), ("🦆/\u200b/\ufeff/?.",),
             ("a\\b/'/\"/'\"/x",), ("\x00/\x7f/\n/\t/\r",),
             ("C:\\folder/file",), ("//a", "b", "c", ".", "..", "d", "", "z"),
             ("a"*65536,), ("é"*32768,), ("a"*32768, "b"*32768)]
    samples = list(edges)
    atoms = ["", "a", ".", "..", "/", "//", "///", "a.", ".a", "a..", ".a.b",
             "a/b", "a//b", "a/./b", "..a", "a/../", "/x", "//x", "///x",
             "\x00", "\\", "a\\b", "\U0001f986", "\u200b", "'", '"', "'\""]
    samples += list(product(atoms, repeat=2))
    samples += list(product(atoms[:19], repeat=3))
    for n in range(5):
        samples.extend(("".join(chars),) for chars in product("a./",repeat=n))
    for ch in map(chr,range(128)):
        samples.extend([(ch,), (f"//x/{ch}.a",), ("a",ch+"./b")])
    # Unicode boundaries and random codepoints, including unassigned and
    # non-printable values, exercise the pinned tuple repr table.
    for i in [*range(0x10000), *[rng.randrange(0x110000) for _ in range(20000)]]:
        if 0xD800 <= i <= 0xDFFF: continue
        ch = chr(i)
        samples.append((f"p/{ch}.x",))
    for _ in range(10000):
        samples.append(tuple(rng.choice(atoms) for _ in range(rng.randrange(9))))
    snap = ("\n".join("\t".join([str(len(a)),*(s.encode().hex() for s in a)])
                      for a in samples)+"\n").encode()
    oracle = ("\n".join(map(expected,samples))+"\n").encode()

    imports = "import pathlib, math\nimport pathlib as PL\nfrom pathlib import PurePosixPath, PurePosixPath as P\n"
    script = imports + ("a=P('//a/./b', '../file').parts\n"
                        "b=a\nprint(a, len(b), bool(a), b[-1], f'{a}')\n"
                        "print(a == P('//a/b/../file').parts, a != PL.PurePosixPath('/a/b/../file').parts)\n"
                        "print(P('x').parts < P('x/y').parts, P('x/y').parts > P('x').parts)\n"
                        "i=-2\nprint(a[i+1], math.sqrt(4.0))\n")
    selectors = ["pathlib.PurePosixPath","PL.PurePosixPath","PurePosixPath","P"]
    selected = edges + rng.sample([a for a in samples if sum(map(len,a))<256],220)
    for i,args in enumerate(selected):
        call = selectors[i%len(selectors)]+"("+", ".join(map(repr,args))+")"
        script += f"print({call}.parts, {call}.name, {call}.suffix)\n"
    errors = [("()",0), ("()", -1), ("('a')",1), ("('a')",-2),
              ("('/')",2**63-1), ("('/')",-(2**63)), ("('/')",2**63),
              ("('/')",-(2**63)-1), ("('a/b')",2**127-1),
              ("('a/b')",-(2**127))]
    rejects = ["P()", "P('a')", "P(4).name", "P(b'a').suffix","P(None).parts",
               "P('a'+'b').name","P(path='a').parts","P(*['a']).parts",
               "P(**{'path':'a'}).parts","P('a').parent","P('a').suffixes",
               "P('a').resolve()","PL.Path('a').name","PL.PureWindowsPath('a').parts",
               "P('a').parts[:1]","P('a').parts[True]","P('a').parts.append('b')",
               "P('a').parts == ['a']",r"P('\ud800').name",
               "P(" + ",".join(["'x'"]*9)+").name",
               f"P({'x'*65537!r}).name",f"P({'é'*32769!r}).parts",
               f"P({'x'*32768!r},{'y'*32769!r}).suffix"]
    native = converter.with_name("native")
    probe = HARNESS.replace("%ADAPTER%",(native/"pathlib_posix.rs").read_text(encoding="utf-8"))
    probe = probe.replace("%DATA%",(native/"shlex_printable.rs").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-pathlib-conf-") as directory:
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
            for args,i in errors:
                source = imports + f"print(P{args}.parts[{i}])\n"
                p = subprocess.run([sys.executable,"-I","-c",source],cwd=path,env=env,
                                   capture_output=True,timeout=30)
                assert p.returncode != 0 and not p.stdout,(args,i,p)
                translate(source)
                actual = run(flags)
                wanted = b"runtime error: "+p.stderr.splitlines()[-1]+b"\n"
                assert actual.returncode==1 and not actual.stdout and b"case.py:4:" in actual.stderr
                assert actual.stderr.endswith(wanted),(args,i,wanted,actual)
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags,data=snap)
            if actual.stdout != oracle:
                for a,want,got in zip(samples,oracle.splitlines(),actual.stdout.splitlines()):
                    if want!=got: raise AssertionError((a,want,got))
            assert actual.returncode==0 and not actual.stderr and actual.stdout==oracle
            print(f"{tag}: {len(selected)+4} CLI print calls, {len(errors)} runtime errors, "
                  f"{len(samples)} native samples match CPython 3.12.16; {len(rejects)} atomic rejects")


if __name__=="__main__":
    main()
