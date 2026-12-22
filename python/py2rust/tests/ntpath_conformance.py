"""Offline Windows lexical path checks against CPython 3.12.16 on any host."""
import argparse
from itertools import product
import ntpath
import os
from pathlib import Path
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
        let path = decode(&line.unwrap());
        let (drive, tail) = adapter::splitdrive(&path);
        assert_eq!(format!("{drive}{tail}"),path);
        writeln!(output,"{}\t{}\t{}", hex(&drive), hex(&tail),
                 hex(&adapter::basename(&path))).unwrap();
    }
}
"""


def expected(path):
    drive, tail = ntpath.splitdrive(path)
    assert drive+tail == path
    return "\t".join(s.encode("utf-8").hex() for s in (drive,tail,ntpath.basename(path)))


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
    rng = random.Random(49)
    edges = ["", "C", "C:", "C:/", "C:\\", "a:relative", "9:foo",
             ":a", "::", "é:é", "🦆:a", "\x00:b", "a/b:c",
             "/", "//", "///", "////", "\\", "\\\\", "\\\\\\", "\\/",
             "//host", "//host/", "//host/share", "//host/share/", "//host/share/a",
             "//host//file", "//./pipe", "//./pipe/x", "//?/C:", "//?/C:/x",
             "//?/UNC", "//?/UNC/", "//?/UNC/server", "//?/UNC/server/",
             "//?/UNC/server/share", "//?/UNC/server/share/x", "//?/uNc/sérver/shäre/file",
             r"\\?\UNC\server\share\path", r"/\?\unC/server\share/file",
             "//?/UncX/server/share", "//?/UNC//share/a",
             "//?/UNC/server//a", r"C:\a/./..\file", "x:../", ".a", "a..",
             "'\"\\x", "\x00/\x7f/\n/\t/\r", "🦆/\u200b/\ufeff/?.",
             "é"*32768+":"+"a", "//host/"+"a"*65536+"/file", "🦆:"+ "é"*32768,
             "\\?/UNC/"+ "x"*65536, "x"*65536]
    samples = list(edges)
    atoms = ["", "a", ":", ".", "/", "\\", "?", ":", "UNC", "unc", "C:", "é", "🦆", "\x00"]
    for n in range(7):
        samples.extend("".join(chars) for chars in product("a:/\\?",repeat=n))
    for n in range(3):
        for prefix in ("//", "\\\\", "//?/UNC/", "\\\\?\\unc\\", "//./", "//?/"):
            samples.extend(prefix+"".join(chars) for chars in product(atoms,repeat=n))
    for i in [*range(0x10000), *[rng.randrange(0x110000) for _ in range(20000)]]:
        if 0xD800 <= i <= 0xDFFF: continue
        ch = chr(i)
        samples.append(ch+":\\a/" + ch)
    for _ in range(10000):
        samples.append("".join(rng.choice(atoms) for _ in range(rng.randrange(1,12))))
    snap = ("\n".join(s.encode().hex() for s in samples)+"\n").encode()
    oracle = ("\n".join(map(expected,samples))+"\n").encode()

    imports = ("import ntpath, math\nimport ntpath as NP\n"
               "from ntpath import splitdrive, splitdrive as S, basename, basename as B\n")
    script = imports + ("from pathlib import PurePosixPath as P\n"
                        "def echo(x: str) -> str:\n"
                        "    print(x)\n"
                        "    return x\n"
                        "a='🦆:'+ '/f'\nb='é'+'🦆'\n"
                        "p=S(a)\n"
                        "print(p,p[0],p[-1],len(p),bool(p),f'{p}')\n"
                        "i=-2\nprint(p[i+1],S(p='C:x'),B(p=a),math.sqrt(4.0))\n"
                        "print(p==P('🦆:', '/f').parts, S('a:z') < S('b:z'))\n"
                        "print(S(echo('a:x')),B(echo('a/b')),S(B('xx/C:x')))\n")
    splits = ["ntpath.splitdrive", "NP.splitdrive", "splitdrive", "S"]
    basenames = ["ntpath.basename", "NP.basename", "basename", "B"]
    selected = edges + rng.sample([a for a in samples if len(a)<256],220)
    for i,path in enumerate(selected):
        call = splits[i%len(splits)] + "(" + repr(path) + ")"
        bcall = basenames[i%len(basenames)] + "(" + repr(path) + ")"
        script += f"print({call}, {bcall}, B({call}[1]))\n"

    rejects = ["S()", "S(2)", "S(b'a')", "S(None)", "S(p='x', q='y')",
               "S('x', p='y')", "S(x='x')", "S(*['a'])", "S(**{'p':'x'})",
               "S('x','y')",r"S('\ud800')","S('a')[:1]", "S('a')[True]",
               "S('a').append('x')", "S('a') == ['','a']",
               "B()", "B('a','b')", "B(1)", "B(b'a')", "B(p='a', q='b')",
               "B('a',p='b')", "B(x='a')", "B(*['a'])", "B(**{'p':'x'})",
               "NP.normpath('abc')", "NP.exists('a')", "NP.abspath('x')",
               "NP.join('a','b')", "B(True)"]
    native = converter.with_name("native")
    probe = HARNESS.replace("%ADAPTER%",(native/"ntpath.rs").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-ntpath-conf-") as directory:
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
            for index in ("2","-3",str(2**63),str(-2**63-1)):
                diagnostic_source=imports+f"print(S('x')[{index}])\n"
                py.write_text(diagnostic_source,encoding="utf-8")
                reference=subprocess.run([sys.executable,"-I",str(py)],cwd=path,env=env,capture_output=True)
                py.unlink()
                translate(diagnostic_source)
                result=run(flags)
                assert result.returncode!=0 and result.stdout==reference.stdout==b"",result
                assert reference.stderr.splitlines()[-1] in result.stderr,result
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags,data=snap)
            if actual.stdout != oracle:
                for a,want,got in zip(samples,oracle.splitlines(),actual.stdout.splitlines()):
                    if want!=got: raise AssertionError((a,want,got))
            assert actual.returncode==0 and not actual.stderr and actual.stdout==oracle
            print(f"{tag}: {len(selected)+4} CLI print calls, 4 runtime index errors, "
                  f"{len(samples)} native samples match CPython 3.12.16; {len(rejects)} atomic rejects")


if __name__=="__main__":
    main()
