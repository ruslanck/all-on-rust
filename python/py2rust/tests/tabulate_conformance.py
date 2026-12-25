#!/usr/bin/env python3
"""Compare bounded literal ASCII plain tables to tabulate 0.10.0."""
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
WHEEL_SHA = "f0b0622e567335c8fabaaa659f1b33bcb6ddfe2e496071b743aa113f8774f2d3"
PREFIX = "import tabulate as T\nfrom tabulate import tabulate as P\n"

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

    fixtures=[PREFIX+"""print(P([['Alice','A'],('Bob','Long name')],tablefmt='plain'))
text=T.tabulate((('N','Text','Long'),['Qwerty','a','B']),tablefmt='plain')
print(text)
print('X'+P([['A'],['Long string'],['B']],tablefmt='plain')+'Y')
print(P([['True','False'],['false','true']],tablefmt='plain'))
"""+f"print(P({[['Name:','Label'],['x~', chr(122)+chr(34)+chr(39)]]!r},tablefmt='plain'))\n"]
    # Explicit punctuation and repeated internal spaces, while excluding edge
    # blanks, controls and numeric-like cells from the documented scope.
    printable=''.join(chr(i) for i in range(32,127))
    final=printable[1:]
    exact=[
        [["A"]], [["A","AA","AAA"]], [["A"],["Longest"],["B"]],
        [["Name  one","a!"],["Second","b\\"]],
        [[f"A{c}z", "B"] for c in printable[0:48]],
        [[f"Q{c}z", "Z"] for c in printable[48:]],
        [[f"A{c}","B"] for c in final[0:48]],
        [[f"A{c}","B"] for c in final[48:]],
        [["NaNx","INFx"], ["Infinity text","E2"]],
        [["A"*128,"B"],["C","D"*128]],
        [["Q"]*16], [["Q"] for _ in range(64)],
    ]
    fixtures.append(PREFIX+"".join(f"print('['+P({table!r},tablefmt='plain')+']')\n" for table in exact))
    max_table=[["A"*128]*16 for _ in range(64)]
    fixtures.append(PREFIX+f"text=P({max_table!r},tablefmt='plain')\nprint(len(text))\nprint(text)\n")

    rng=random.Random(117)
    def cell():
        n=rng.randrange(1,41)
        if n==1:return rng.choice(string.ascii_letters)
        word=rng.choice(string.ascii_letters)+''.join(rng.choices(printable,k=n-2))+rng.choice(final)
        if word.lower() in {"nan","inf","infinity"}: word+="x"
        return word
    for _ in range(12):
        group=[PREFIX]
        for j in range(25):
            r=rng.randint(1,8);c=rng.randint(1,6)
            table=[tuple(cell() for _ in range(c)) if rng.choice((True,False)) else [cell() for _ in range(c)] for _ in range(r)]
            if rng.choice((True,False)):table=tuple(table)
            group.append(f"print('BEGIN'+{'T.tabulate' if j%2 else 'P'}({table!r},tablefmt='plain')+'END')\n")
        fixtures.append(''.join(group))
    bad=["P()", "P([['A']])", "P([['A']],'plain')", "P([['A']],tablefmt='simple')",
         "P([['A']],tablefmt='plain',headers=['Header'])", "P([['A']],tablefmt='plain',disable_numparse=True)",
         "P([['A']],tablefmt='plain',stralign='center')", "P(tabular_data=[['A']],tablefmt='plain')",
         "P(*[[['A']]],tablefmt='plain')", "P([['A']],**{'tablefmt':'plain'})",
         "fmt='plain';P([['A']],tablefmt=fmt)", "P([],tablefmt='plain')", "P([[]],tablefmt='plain')",
         "P([['A'],['B','C']],tablefmt='plain')", "P(['A'],tablefmt='plain')",
         "P([[1]],tablefmt='plain')", "P([[True]],tablefmt='plain')", "P([[None]],tablefmt='plain')",
         "P([[b'A']],tablefmt='plain')", "P([['A'+'B']],tablefmt='plain')",
         "cell='A';P([[cell]],tablefmt='plain')", "row=['A'];P([row],tablefmt='plain')",
         "P([[*['A']]],tablefmt='plain')", "P([[f'A']],tablefmt='plain')",
         "f=P", "T.simple_separated_format(';')", "from tabulate import *",
         "from tabulate import simple_separated_format", "from tabulate import tabulate as print",
         "import tabulate as __annotations__", "P([[open('MUST_NOT_EXIST','w')]],tablefmt='plain')"]
    unsupported=['','0foo','123','-1',' A','A ','A\nB','A\rB','A\tB','A\x1b[31m','A\x00',
                 'кириллица','Aé','NaN','INF','Infinity','A'*129,'1e4','0xFF','+1','-Inf']
    bad += [f"P([[{data!r}]],tablefmt='plain')" for data in unsupported]
    bad += [f"P({table!r},tablefmt='plain')" for table in ([["A"]]*65,[["A"]*17])]
    counts={"runs":0,"stdout":0,"atomic":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="tabulate-reference-") as tmp:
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
        ok(run([sys.executable,"-S","-c","import tabulate; from importlib.metadata import version; assert version('tabulate')=='0.10.0'"],root,refenv))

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
            if i==2:assert want.stdout.startswith(b"133055\n") and len(want.stdout)==133063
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
        for i,(source,used) in enumerate((("print(1)",False),("import tabulate\nprint(1)",False),
                                           (PREFIX+"print(P([['A']],tablefmt='plain'))",True))):
            d,path=paths("unused"+str(i),source);got=ok(run([sys.executable,converter,path],d))
            assert (b"mod py_tabulate {" in got.stdout)==used
            counts["unused"]+=1
    print(counts,"300 randomized tables, exact capacity and punctuation; exact CPython output from real debug/optimized Rust")

if __name__=="__main__":
    main()
