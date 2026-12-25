#!/usr/bin/env python3
"""Finite independently authored noun vocabulary vs pinned inflect 7.6.0."""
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
# Official PyPI wheel metadata. Reference packages only; never installed or
# used to generate/copy a Rust vocabulary or algorithm.
WHEELS = {
    "inflect-7.6.0-py3-none-any.whl": "9fefad5c0c174d8a38f8c33d3033817e38fca8475f7f226c62efc39d46c83e8a",
    "jaraco.functools-4.1.0-py3-none-any.whl": "ad159f13428bc4acbf5541ad6dec511f91573b90fba04df61dafa2a1231cf649",
    "more_itertools-10.6.0-py3-none-any.whl": "6eb054cb4b6db1473f6e15fcc676a08e4732548acd47c708f0e179c2c7c01e89",
    "typeguard-4.4.2-py3-none-any.whl": "77a78f11f09777aeae7fa08585f33b5f4ef0e7335af40005b0c422ed398ff48c",
    "typing_extensions-4.12.2-py3-none-any.whl": "04e5ca0351e0f3f85c6853954072df659d0d13fac324d0072316b67d7794700d",
}
NOUNS = """
cat dog book pen pencil apple banana orange car train plane boat chair table door window house room wall floor cup bottle spoon fork plate bowl tree flower bird horse cow goat pig duck rabbit elephant lion tiger bear panda turtle snake frog bee ant shoe sock hat coat shirt jacket bag computer phone keyboard screen picture photo piano radio video robot student teacher doctor nurse farmer worker friend parent sister brother river mountain lake road park garden school shop letter card clock ball toy key day boy monkey
box fox bus church bench watch brush dish glass class wish match dress potato tomato hero
baby city country story party family lady puppy cherry library butterfly
child person man woman mouse tooth foot goose ox leaf knife wife wolf life loaf quiz
deer fish sheep moose series species aircraft
""".split()
PREFIX = "import inflect as I\nfrom inflect import engine as E\n"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-dir",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py")
    parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args()
    converter=args.converter.resolve()
    assert sys.version_info[:3]==(3,12,16)
    assert len(NOUNS)==len(set(NOUNS))==139
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE")}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8",LC_ALL="C")
    native=env|{"PATH":""}
    def run(cmd,cwd,environ=env):
        return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def ok(result):
        assert result.returncode==0,(result.args,result.stdout,result.stderr)
        return result

    fixtures=[PREFIX+"""def seen(w: str)->str:
    print(w)
    return w
word='child'
print(E().plural(seen(word)), I.engine().plural('box'), E().plural('fish'))
print(E().plural('c'+'ity'), E().plural('person'))
for i in range(3):
    print(E().plural('child' if i == 1 else 'man'))
"""]
    for start in range(0,len(NOUNS),32):
        fixtures.append(PREFIX+"".join(
            f"word={word!r}\nprint({'I.engine' if (i%2) else 'E'}().plural(word))\n"
            for i,word in enumerate(NOUNS[start:start+32])))
    rng=random.Random(114)
    for _ in range(4):
        fixtures.append(PREFIX+"".join(f"print(E().plural({rng.choice(NOUNS)!r}))\n" for _ in range(40)))

    bad=["E()", "E('x').plural('cat')", "E(**{}).plural('cat')", "E(*[]).plural('cat')",
         "E().plural()", "E().plural('cat',2)", "E().plural('cat',count=2)", "E().plural(word='cat')",
         "E().plural(*['cat'])", "E().plural(**{})", "E().plural(1)", "E().plural(True)", "E().plural(b'cat')",
         "E().plural(None)", "E().plural", "E().plural_noun('cat')", "E().singular_noun('cats')",
         "stored=E(); stored.plural('cat')", "from inflect import *", "from inflect import plural",
         "from inflect import engine as print", "import inflect as __annotations__",
         "E().plural(open('MUST_NOT_EXIST','w'))"]
    unsupported=["","Cat","CAT","chILd","cats","thief","unknown","cat "," cat","two cats","cat\x00",
                 "кириллица","é","😀","a"*16,"a"*17,"child\n","1","cat-dog","\tcat"]
    counts={"runs":0,"stdout":0,"atomic":0,"runtime":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="inflect-reference-") as tmp:
        root=Path(tmp);ref=root/"reference";ref.mkdir()
        for filename,digest in WHEELS.items():
            archive=args.reference_dir/filename
            assert hashlib.sha256(archive.read_bytes()).hexdigest()==digest,filename
            with zipfile.ZipFile(archive) as z:
                for m in z.infolist():
                    name=PurePosixPath(m.filename)
                    assert not name.is_absolute() and ".." not in name.parts and not m.is_dir() and m.file_size<60_000_000
                    assert not name.name.endswith((".pth",".so",".pyd",".dll"))
                    dst=ref.joinpath(*name.parts)
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    data=z.read(m)
                    if dst.exists():
                        assert dst.read_bytes()==data
                    else:
                        dst.write_bytes(data)
        refenv=env|{"PYTHONPATH":str(ref)}
        check_versions=("from importlib.metadata import version; import inflect; "
            "assert version('inflect')=='7.6.0' and version('jaraco.functools')=='4.1.0' "
            "and version('more-itertools')=='10.6.0' and version('typeguard')=='4.4.2' "
            "and version('typing-extensions')=='4.12.2'")
        ok(run([sys.executable,"-S","-c",check_versions],root,refenv))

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
                assert (got.stdout,got.stderr)==(want.stdout,b""),(mode,source[:200],got.stdout,want.stdout)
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
        for i,data in enumerate(unsupported):
            d,path,rs=translate("err"+str(i),PREFIX+f"word={data!r}\nprint('before')\nprint(E().plural(word))\n")
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=run([exe],d,native)
                assert got.returncode!=0 and got.stdout==b"before\n"
                assert b"ValueError: outside supported inflect lowercase English noun vocabulary" in got.stderr
                assert b"fixture.py:5:" in got.stderr,(data,got.stderr)
                counts["runtime"]+=1
        for i,(source,used) in enumerate((("print(1)",False),("import inflect\nprint(1)",False),
                                           (PREFIX+"print(E().plural('cat'))",True))):
            d,path=paths("unused"+str(i),source);got=ok(run([sys.executable,converter,path],d))
            assert (b"mod py_inflect {" in got.stdout)==used
            counts["unused"]+=1
    print(counts,"139 distinct nouns, 160 randomized repetitions; exact CPython output from real debug/optimized Rust")

if __name__=="__main__":
    main()
