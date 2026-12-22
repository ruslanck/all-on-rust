"""Offline differential checks for ASCII ipaddress.IPv4Address(literal).compressed (CPython 3.12.16)."""
import argparse
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
from ipaddress import AddressValueError, IPv4Address

ROOT = Path(__file__).resolve().parents[1]
HARNESS = """mod py_rt {
    pub type Pos = (usize, usize);
    pub fn fail(_pos: Pos, message: &str) -> ! { panic!("{message}"); }
}
mod adapter {
%RUNTIME%
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let data = (0..line.len()).step_by(2).map(|i|
            u8::from_str_radix(&line[i..i+2],16).unwrap()).collect::<Vec<_>>();
        let source = String::from_utf8(data).unwrap();
        match adapter::parse_compressed(&source) {
            Ok(value) => writeln!(output, "ok\\t{value}").unwrap(),
            Err(err) => writeln!(output, "err\\t{err}").unwrap(),
        }
    }
}
"""


def expected(s):
    try:
        return "ok\t" + IPv4Address(s).compressed
    except AddressValueError as exc:
        return "err\tipaddress.AddressValueError: " + str(exc)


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
    env = os.environ | {"PYTHONDONTWRITEBYTECODE":"1", "PYTHONIOENCODING":"utf-8"}
    rng = random.Random(46)
    ascii_all = "".join(map(chr, range(128)))
    edges = ["0.0.0.0", "255.255.255.255", "192.0.2.1", "1.10.100.254",
             "", ".", "...", "....", "1.2.3.", "1.2..3", "1.2.3",
             "1.2.3.4.5", "1.2.3.4/32", "/", "0.01.2.3", "0000.1.1.1",
             "256.0.0.0", "999.0.0.0", "01x.2.3.4", "0000x.1.2.3",
             "a.02.333.4", "1.2.3.+4", "1.2.3. 4", "1.2.3.4\t",
             "1.2.3.'", '1.2.3."', "1.2.3.'\"\\\x1c", "1000.0000..",
             "7"*65536, "."*65536, "0.0.0."+"9"*(65536-6)]
    samples = list(edges)
    # Exhaustive octet decimal values and one-/two-byte ASCII octets in
    # every address position; malformed character and length priority.
    for slot in range(4):
        for octet in (["", *map(str,range(1001)),
                      *[f"{i:02}" for i in range(100)],
                      *[f"{i:03}" for i in range(1000)],
                      *ascii_all]):
            parts = ["1","20","255","0"]
            parts[slot] = octet
            samples.append(".".join(parts))
    for left in ascii_all:
        for right in ascii_all:
            samples.append(left+right+".2.3.4")
            samples.append("1.2.3."+left+right)
    for _ in range(20000):
        samples.append(".".join(str(rng.randrange(256)) for _ in range(4)))
    for _ in range(15000):
        n = rng.randrange(1,8)
        samples.append(".".join("".join(rng.choices("0123456789"+ascii_all,k=rng.randrange(0,6))) for _ in range(n)))
    for _ in range(10000):
        p = [str(rng.randrange(256)) for _ in range(4)]
        for _ in range(rng.randrange(1,4)):
            j=rng.randrange(4)
            p[j]=rng.choice(["0","00","+","-","\x00","\n","/",".","'","\"","\\",""])+p[j]
        samples.append(".".join(p))
    snap = ("\n".join(s.encode().hex() for s in samples)+"\n").encode()
    oracle = ("\n".join(map(expected,samples))+"\n").encode()

    imports = "import ipaddress, math\nimport ipaddress as IP\nfrom ipaddress import IPv4Address, IPv4Address as V\n"
    script = imports + ("s=IPv4Address('192.0.2.1').compressed\n"
                        "print(s, len(s), bool(s), s=='192.0.2.1')\n"
                        "print(f'{s}', math.sqrt(16.0))\n")
    selectors = ["IPv4Address", "IP.IPv4Address", "V", "ipaddress.IPv4Address"]
    accepted = [s for s in edges if expected(s).startswith("ok\t")]
    accepted += rng.sample([s for s in samples if len(s)<1024 and expected(s).startswith("ok\t")],240)
    for i, s in enumerate(accepted):
        arg = ("address=" if i%2 else "")+repr(s)
        script += f"print({selectors[i%4]}({arg}).compressed)\n"
    invalid = edges[4:-3] + ["\x00.2.3.4", "1.2.3.\x7f", "1.2.3.\v",
                             "1.2.0000.x", "1.2.3.000", "1.2.3.0000",
                             "1.2.3.999", "0.0.0.0/0", "x/y"]
    rejects = ["V()", "V('1.2.3.4')", "V(1).compressed", "V(None).compressed",
               "V(b'1234').compressed", "V('1.2.3.'+'4').compressed", "V(address=s).compressed",
               "V('a', address='b').compressed", "V(addr='a').compressed", "V('a', 4).compressed",
               "V('1.2.3.4').packed", "V('1.2.3.4').compressed()",
               "IP.IPv6Address('::1').compressed", "V(*['1.2.3.4']).compressed",
               "V(**{'address':'1.2.3.4'}).compressed", "V('١.2.3.4').compressed",
               "V('１.2.3.4').compressed", "V('\\ud800').compressed",
               f"V({'1'*65537!r}).compressed"]
    native = converter.with_name("native") / "ipaddress_v4.rs"
    probe = HARNESS.replace("%RUNTIME%", native.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-ipv4-conf-") as directory:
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
                               env=env|{"PATH":""},timeout=30)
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

        # Avoid OS argument-length constraints: invoke reference on a file.
        py.write_text(script, encoding="utf-8")
        ref = subprocess.run([sys.executable,"-I",str(py)],cwd=path,env=env,
                             capture_output=True,check=True,timeout=30)
        py.unlink()
        for tag, flags in (("debug",[]),("optimized",["-O"])):
            translate(script)
            actual = run(flags)
            assert actual.returncode==0 and not actual.stderr and actual.stdout==ref.stdout,actual
            for s in invalid:
                source = imports + f"print(V({s!r}).compressed)\n"
                p = subprocess.run([sys.executable,"-I","-c",source],cwd=path,env=env,
                                   capture_output=True,timeout=30)
                assert p.returncode != 0 and not p.stdout,(s,p)
                translate(source)
                actual = run(flags)
                wanted = b"runtime error: "+p.stderr.splitlines()[-1]+b"\n"
                assert actual.returncode==1 and not actual.stdout and b"case.py:4:" in actual.stderr
                assert actual.stderr.endswith(wanted),(s,wanted,actual)
            rs.write_text(probe, encoding="utf-8")
            actual = run(flags,data=snap)
            if actual.stdout != oracle:
                for s,want,got in zip(samples,oracle.splitlines(),actual.stdout.splitlines()):
                    if want!=got:
                        raise AssertionError((s,want,got))
            assert actual.returncode==0 and not actual.stderr and actual.stdout==oracle
            print(f"{tag}: {len(ref.stdout.splitlines())} CLI lines, {len(invalid)} runtime errors, "
                  f"{len(samples)} native samples match CPython 3.12.16; {len(rejects)} atomic rejects")


if __name__=="__main__":
    main()
