"""Offline differential checks for ASCII uuid.UUID(literal).hex (CPython 3.12.16)."""
import argparse
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
from uuid import UUID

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
        match adapter::parse_hex(&source) {
            Ok(value) => writeln!(output, "ok\\t{value}").unwrap(),
            Err(err) => writeln!(output, "err\\t{err}").unwrap(),
        }
    }
}
"""


def expected(s):
    try:
        return "ok\t" + UUID(s).hex
    except ValueError as exc:
        return "err\tValueError: " + str(exc)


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
    rng = random.Random(45)
    alphabet = "0123456789abcdefABCDEF"
    digits = "abcdef0123456789ABCDEF0123456789AB"
    ascii_all = "".join(map(chr, range(128)))
    edges = [digits, "0"*32, "f"*32, "F"*32, "", "0"*31, "0"*33,
             "urn:uuid:"+digits, "uuid:urn:"+digits, "URN:"+digits,
             "{{}"+digits+"}{", "-"*(65536-32)+digits,
             "UuId:"+digits, "urn:"+digits[:16]+"uuid:"+digits[16:],
             "0x_"+"f"*29, "0X__"+"f"*28, "+"+"F"*31,
             "a_b_c_d_e_f_0_1_2_3_4_5_6_7_8_90", "f"*31+"_"]
    samples = list(edges)
    # Every ASCII byte at each nibble, at each end, plus both-quote/error
    # combinations. Include non-printing bytes (particularly VT/FF and 1c..1f).
    samples.extend(digits[:i]+ch+digits[i+1:]
                   for i in range(32) for ch in ascii_all)
    samples.extend(left+"f"*30+right for left in ascii_all for right in ascii_all)
    patterns = ["", "+", "0x", "0X", "0x_", "0X_", "+0x", "+0x_", "++", "0x__"]
    ws = " \t\n\r\v\f"
    for _ in range(30000):
        lead = "".join(rng.choices(ws,k=rng.randrange(4)))+rng.choice(patterns)
        tail = "".join(rng.choices(ws,k=rng.randrange(4)))
        middle = "".join(rng.choices(alphabet+"___",k=32-len(lead)-len(tail)))
        raw = lead+middle+tail
        if rng.randrange(3)==0:
            at = rng.randrange(33)
            raw = raw[:at]+rng.choice(["urn:","uuid:","--","urn:uuid:"])+raw[at:]
        if rng.randrange(4)==0:
            raw = rng.choice(["{", "}", "{{}}"]) + raw + rng.choice(["{", "}", "{}}"])
        samples.append(raw)
    for _ in range(10000):
        n = rng.randrange(22,42)
        samples.append("".join(rng.choices(alphabet+ascii_all,k=n)))
    for _ in range(10000):
        raw = "".join(rng.choices(alphabet,k=32))
        raw = "".join((rng.choice(["-","uuid:","urn:",""])+c
                       if rng.randrange(4)==0 else c) for c in raw)
        samples.append(raw)
    snap = ("\n".join(s.encode().hex() for s in samples)+"\n").encode()
    oracle = ("\n".join(map(expected,samples))+"\n").encode()

    # Fixed import aliases, assignment and string operations, then seeded
    # literal forms selected from both normal and permissive ASCII syntax.
    imports = "import uuid, math\nimport uuid as U\nfrom uuid import UUID, UUID as V\n"
    script = imports + ("s=UUID('00112233445566778899AABBCCDDEEFF').hex\n"
                        "print(s, len(s), bool(s), s=='00112233445566778899aabbccddeeff')\n"
                        "print(f'{s}', math.sqrt(16.0))\n")
    selectors = ["UUID", "U.UUID", "V", "uuid.UUID"]
    accepted = [s for s in edges if expected(s).startswith("ok\t")]
    accepted += rng.sample([s for s in samples if len(s)<1024 and expected(s).startswith("ok\t")],240)
    for i, s in enumerate(accepted):
        arg = ("hex=" if i%2 else "")+repr(s)
        script += f"print({selectors[i%4]}({arg}).hex)\n"
    invalid = ["", "0"*31, "0"*33, "URN:"+"f"*32, "f"*31+"g", "f"*31+"_",
               "_"+"a"*31, "0x__"+"f"*28, "0x"+"_"*30, "'"+"f"*31, '"'+ "f"*31,
               "'"+'"'+"f"*30, "\\"+"f"*31, "\0"+"f"*31,
               *[c+"f"*31 for c in "\x1c\x1d\x1e\x1f\x7f"],
               "+"+" "*30+"a", "a"+" "*30+"f", "ur-n:"+digits]
    rejects = ["V()", "V('a')", "V(1).hex", "V(None).hex", "V(b'abc').hex",
               "V('a'+'b').hex", "V(hex=s).hex", "V('0', hex='1').hex",
               "V(int=1).hex", "V('0', version=4).hex", "V('0').version", "V('0').hex()",
               "U.uuid4()", "V(*['0']).hex", "V(**{'hex':'0'}).hex",
               "V('٠'*32).hex", "V('０000').hex", "V('\\ud800').hex",
               f"V({'-'*65505+digits!r}).hex"]
    native = converter.with_name("native") / "uuid_hex.rs"
    probe = HARNESS.replace("%RUNTIME%", native.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aor-uuid-hex-conf-") as directory:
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
                source = imports + f"print(V({s!r}).hex)\n"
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
