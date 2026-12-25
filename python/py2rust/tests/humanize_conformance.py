#!/usr/bin/env python3
"""Compare bounded nonnegative i128 intcomma to humanize 4.17.0."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import random
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WHEEL_SHA = "02d0899527760efe18011944f882df4970943b4cdff7b5a0ba7fed43a576ef98"
PREFIX = "import humanize as H\nfrom humanize import intcomma as I\n"
MAX = (1 << 127) - 1
MIN = -(1 << 127)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py")
    parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args()
    converter=args.converter.resolve()
    assert sys.version_info[:3]==(3,12,16)
    assert hashlib.sha256(args.reference.read_bytes()).hexdigest()==WHEEL_SHA
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE")}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8",LC_ALL="C")
    native=env|{"PATH":""}
    def run(cmd,cwd,environ=env):
        return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def ok(result):
        assert result.returncode==0,(result.args,result.stdout,result.stderr)
        return result

    fixtures=[PREFIX+"""def seen(n: int)->int:
    print(n)
    return n
word=1234567
print(I(seen(word)), H.intcomma(0), I(999), I(1000))
print('число: '+I(1000000+23))
for i in range(3):
    print(I(1000+i))
"""]
    exact=sorted({0,1,2,MAX,MAX-1,MAX-2} |
                 {10**k+i for k in range(39) for i in (-2,-1,0,1,2) if 0<=10**k+i<=MAX})
    for start in range(0,len(exact),50):
        fixtures.append(PREFIX+"".join(f"n={n}\nprint({'H.intcomma' if i%2 else 'I'}(n))\n"
                                      for i,n in enumerate(exact[start:start+50])))
    rng=random.Random(116)
    for _ in range(8):
        numbers=[rng.randrange(1<<rng.randint(0,127)) for _ in range(150)]
        fixtures.append(PREFIX+"".join(f"print({'H.intcomma' if i%2 else 'I'}({n}))\n"
                                      for i,n in enumerate(numbers)))
    bad=["I()", "I(1,2)", "I(1,ndigits=0)",
         "I(value=1)", "I(*[1])", "I(**{})", "I(True)", "I(False)", "I(1.0)",
         "I('1234')", "I(b'1234')", "I(None)", "I([1])", "I(1j)",
         f"I({MAX+1})", f"I({MIN-1})",
         "f=I", "H.naturalsize(1000)", "from humanize import *", "from humanize import intword",
         "from humanize import intcomma as print", "import humanize as __annotations__",
         "I(open('MUST_NOT_EXIST','w'))"]
    unsupported=[-1,-9,-10,-999,-1000,-1001,-10**20,MIN,MIN+1,-MAX]
    counts={"runs":0,"stdout":0,"atomic":0,"runtime":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="humanize-reference-") as tmp:
        root=Path(tmp);ref=root/"reference";ref.mkdir()
        # Official pure wheel is a reference-only behavioral oracle.
        with zipfile.ZipFile(args.reference) as z:
            for m in z.infolist():
                name=PurePosixPath(m.filename)
                assert not name.is_absolute() and ".." not in name.parts and not m.is_dir() and m.file_size<60_000_000
                assert not name.name.endswith((".pth",".so",".pyd",".dll"))
                dst=ref.joinpath(*name.parts)
                dst.parent.mkdir(parents=True,exist_ok=True)
                assert not dst.exists()
                dst.write_bytes(z.read(m))
        refenv=env|{"PYTHONPATH":str(ref)}
        ok(run([sys.executable,"-S","-c","import humanize; from importlib.metadata import version; assert version('humanize')=='4.17.0'"],root,refenv))

        def paths(n,source):
            d=root/str(n);d.mkdir();path=d/"fixture.py";path.write_text(source)
            return d,path
        def translate(n,source):
            d,path=paths(n,source);rs=d/"code.rs"
            ok(run([sys.executable,converter,path,"-o",rs],d))
            return d,path,rs

        for i,source in enumerate(fixtures):
            d,path,rs=translate(i,source)
            want=ok(run([sys.executable,"-S",path],d,refenv))
            assert not want.stderr
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=ok(run([exe],d,native))
                assert (got.stdout,got.stderr)==(want.stdout,b""),(mode,source[:200],got.stdout[:200],want.stdout[:200])
                counts["runs"]+=1;counts["stdout"]+=len(got.stdout)
        for i,statement in enumerate(bad):
            d,path=paths("bad"+str(i),PREFIX+statement+"\n");rs=d/"code.rs"
            got=run([sys.executable,converter,path],d)
            assert got.returncode!=0 and not got.stdout and b"error:" in got.stderr
            got=run([sys.executable,converter,path,"-o",rs],d)
            assert got.returncode!=0 and not rs.exists() and not (d/"MUST_NOT_EXIST").exists()
            rs.write_bytes(b"old")
            got=run([sys.executable,converter,path,"-o",rs],d)
            assert got.returncode!=0 and rs.read_bytes()==b"old" and not (d/"MUST_NOT_EXIST").exists()
            counts["atomic"]+=3
        for i,n in enumerate(unsupported):
            d,path,rs=translate("err"+str(i),PREFIX+f"n={n}\nprint('before')\nprint(I(n))\n")
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=run([exe],d,native)
                assert got.returncode!=0 and got.stdout==b"before\n"
                assert b"ValueError: outside supported humanize nonnegative intcomma subset" in got.stderr
                assert b"fixture.py:5:" in got.stderr,(n,got.stderr)
                counts["runtime"]+=1
        for i,(source,used) in enumerate((("print(1)",False),("import humanize\nprint(1)",False),
                                           (PREFIX+"print(I(0))",True))):
            d,path=paths("unused"+str(i),source);got=ok(run([sys.executable,converter,path],d))
            assert (b"mod py_humanize {" in got.stdout)==used
            counts["unused"]+=1
    print(counts,f"{len(exact)} exact boundaries, 1200 randomized operations; exact CPython output from real debug/optimized Rust")

if __name__=="__main__":
    main()
