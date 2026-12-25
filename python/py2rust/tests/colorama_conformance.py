#!/usr/bin/env python3
"""Compare independently generated SGR string constants to colorama 0.4.6."""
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
WHEEL_SHA = "4f1d9991f5acc0ca119f9d443620b77f9d6b33703e51011c16baf57afb285fc6"
PREFIX = "import colorama as C\nfrom colorama import Fore as F, Back as B, Style as S\n"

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

    # Independently enumerated standard SGR names and code ranges.
    names=["BLACK","RED","GREEN","YELLOW","BLUE","MAGENTA","CYAN","WHITE"]
    cases=[]
    for group,alias,base,light in [("Fore","F",30,90),("Back","B",40,100)]:
        cases += [(f"C.{group}.{name}",f"{alias}.{name}",base+i) for i,name in enumerate(names)]
        cases += [(f"C.{group}.LIGHT{name}_EX",f"{alias}.LIGHT{name}_EX",light+i) for i,name in enumerate(names)]
        cases += [(f"C.{group}.RESET",f"{alias}.RESET",base+9)]
    cases += [(f"C.Style.{name}",f"S.{name}",code) for name,code in
              [("BRIGHT",1),("DIM",2),("NORMAL",22),("RESET_ALL",0)]]
    assert len(cases)==38
    fixtures=[PREFIX+"""def colored(s: str)->str:
    return F.RED+s+S.RESET_ALL
text=colored('Привет')
print(text)
print(C.Fore.LIGHTCYAN_EX+'x'+C.Back.RESET+C.Style.NORMAL, len(F.RED), F.RED == C.Fore.RED)
print(C.Fore.RESET+B.RED+S.BRIGHT+S.DIM)
for i in range(3):
    print(F.GREEN, 'тест', S.RESET_ALL, sep='',end='')
print()
"""]
    all_lines=[PREFIX]
    for full,alias,code in cases:
        all_lines.append(f"print({full}, {alias}, len({alias}), {full}=={alias}, sep='|')\n")
    fixtures.append(''.join(all_lines))
    fixtures.append("import colorama\nfrom colorama import Fore, Back, Style\n"
                    +"".join(f"print({full.replace('C.','colorama.')}, {full[2:]}, sep='',end='')\n"
                            for full,_,_ in cases))
    rng=random.Random(118)
    text_values=["","text","Привет","日本語","line\nnext","\t", "special ' \\ \""]
    for _ in range(5):
        group=[PREFIX]
        for j in range(150):
            left,right = [rng.choice(cases)[rng.randrange(2)] for _ in range(2)]
            content=rng.choice(text_values)
            group.append(f"print({left}+{content!r}+{right}, len({left}), {left}=={right}, sep='|')\n")
        fixtures.append(''.join(group))
    bad=["print(F)", "print(C.Fore)", "stored=B", "stored=C.Style", "F()", "C.Fore()", "F.RED()",
         "C.Fore.RED()", "print(F.PURPLE)", "print(C.Style.UNKNOWN)", "print(B.LIGHTRED)",
         "print(F.__dict__)", "print(C.Fore.__class__)", "print(C.Fore.RED.foo)",
         "F.RED='bad'", "C.Back.BLUE='bad'", "F=1", "C=1",
         "getattr(F,'RED')", "getattr(C.Fore,'RED')", "C.init()", "C.init(autoreset=True)",
         "C.deinit()", "C.reinit()", "C.just_fix_windows_console()", "C.AnsiToWin32(None)",
         "from colorama import init", "from colorama import *", "from colorama import Fore as print",
         "import colorama as __annotations__", "from colorama.ansi import Fore", "import colorama.ansi",
         "C.Fore.RED(open('MUST_NOT_EXIST','w'))"]
    counts={"runs":0,"stdout":0,"atomic":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="colorama-reference-") as tmp:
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
        ok(run([sys.executable,"-S","-c","import colorama; from importlib.metadata import version; assert version('colorama')=='0.4.6'"],root,refenv))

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
            if i==1:
                expected=b"".join((f"\x1b[{code}m|\x1b[{code}m|{len(str(code))+3}|True\n").encode() for _,_,code in cases)
                assert want.stdout==expected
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
        d,path=paths("unused","print(1)\n");baseline=ok(run([sys.executable,converter,path],d)).stdout
        for imports in ("import colorama\n",PREFIX,"from colorama import Fore, Back, Style\n"):
            path.write_text(imports+"print(1)\n")
            assert ok(run([sys.executable,converter,path],d)).stdout==baseline
            counts["unused"]+=1
    print(counts,"38 constants, 750 randomized combinations; exact raw CPython output from real debug/optimized Rust")

if __name__=="__main__":
    main()
