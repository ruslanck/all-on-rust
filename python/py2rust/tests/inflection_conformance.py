#!/usr/bin/env python3
"""Compare bounded ASCII identifier transformations with inflection 0.6.1."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import random
import string
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WHEEL_SHA = "5e42274ef4b166485d216e58972a06fd4e99bfcc6b4de24ae3ae00d7b0b033c3"
PREFIX = "import inflection as I\nfrom inflection import underscore as U, camelize as C\n"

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

    fixtures=[PREFIX+"""def seen(w: str)->str:
    print(w)
    return w
word='myHTTP2Server'
print(U(seen(word)), I.underscore('Foo-Bar'))
print(C('api_v2_client'), I.camelize('a_2d'))
print(C(U('XMLHttpRequest')), U('HTTP2XX'), C('HTTP_server'), U('a1B2'))
"""]
    exact=["a","A","x9","HTTPServer","X2Yz","ABc","myHTTP2Server","HTTP2XX","NASA",
           "HTTP_server","api_v2_client","a_2d","MyHTTPCode","a_B","abCDef","A1b",
           "AAAB","AAABb","a_B00z","a9_0A","a2_b9","a"*4096,"A"*4096,
           "aB"*2048,"a_"*2047+"a1","AbC1"*1024]
    hyphen=["Foo-Bar","foo-Bar","XML-HTTP2-Server","x-9A","a-"*2047+"AB","A_B-C_D"]
    fixtures.append(PREFIX+"".join(f"w={data!r}\nprint(U(w), C(w))\n" for data in exact)
                    +"".join(f"print(U({data!r}))\n" for data in hyphen))
    rng=random.Random(115)
    def identifier(hyphen_ok):
        letters=string.ascii_letters
        alphabet=letters+string.digits
        result=rng.choice(letters)+''.join(rng.choices(alphabet,k=rng.randrange(20)))
        for _ in range(rng.randrange(5)):
            result+=rng.choice("_-" if hyphen_ok else "_")+''.join(rng.choices(alphabet,k=rng.randint(1,15)))
        return result
    for _ in range(6):
        group=[PREFIX]
        for j in range(100):
            unders=identifier(True);camel=identifier(False)
            group.append(f"print({'I.underscore' if j%2 else 'U'}({unders!r}), {'I.camelize' if j%3 else 'C'}({camel!r}))\n")
        fixtures.append(''.join(group))
    bad=["U()", "C()", "U('x','y')", "C('x',True)", "C('x',uppercase_first_letter=True)",
         "C('x',uppercase_first_letter=False)", "U(word='x')", "C(string='x')",
         "U(*['x'])", "C(**{})", "U(1)", "C(True)", "U(b'x')", "C(None)",
         "f=U", "f=C", "I.pluralize('cat')", "from inflection import *", "from inflection import tableize",
         "from inflection import underscore as print", "import inflection as __annotations__",
         "U(open('MUST_NOT_EXIST','w'))"]
    unsupported=["","0foo","_foo","-foo","foo_","foo-","foo__bar","foo--bar","foo_-bar",
                 "foo bar","Foo::Bar","a/b","a.b","a\x00","кириллица","é","😀","a"*4097,
                 "foo\n","a\tB"]
    runtime=[("underscore","U",w) for w in unsupported]
    runtime += [("camelize","C",w) for w in unsupported+["foo-bar"]]
    counts={"runs":0,"stdout":0,"atomic":0,"runtime":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="inflection-reference-") as tmp:
        root=Path(tmp);ref=root/"reference";ref.mkdir()
        # Pinned official pure-Python wheel used only as a behavioral oracle.
        # Extract verified safe files; never install or copy source/data to Rust.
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
        ok(run([sys.executable,"-S","-c","import inflection; from importlib.metadata import version; assert version('inflection')=='0.6.1'"],root,refenv))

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
        for i,(name,alias,data) in enumerate(runtime):
            d,path,rs=translate("err"+str(i),PREFIX+f"word={data!r}\nprint('before')\nprint({alias}(word))\n")
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=run([exe],d,native)
                assert got.returncode!=0 and got.stdout==b"before\n"
                assert f"ValueError: outside supported inflection {name} ASCII identifier subset".encode() in got.stderr
                assert b"fixture.py:5:" in got.stderr,(data,got.stderr)
                counts["runtime"]+=1
        for i,(source,used) in enumerate((("print(1)",False),("import inflection\nprint(1)",False),
                                           (PREFIX+"print(U('cat'))",True),(PREFIX+"print(C('cat'))",True))):
            d,path=paths("unused"+str(i),source);got=ok(run([sys.executable,converter,path],d))
            assert (b"mod py_inflection {" in got.stdout)==used
            counts["unused"]+=1
    print(counts,"1200 randomized operations; exact CPython output from real debug/optimized Rust")

if __name__=="__main__":
    main()
