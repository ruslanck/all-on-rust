#!/usr/bin/env python3
"""Verify forced-red string wrapping against termcolor 3.4.0, reference only."""
import argparse
import hashlib
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WHEEL_SHA = "eacb73868bc126e423bce347b91a8bbe437851dd2ac6adaf917bfcb087b44d76"
PREFIX = "import termcolor as T\nfrom termcolor import colored as C\n"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--converter", type=Path, default=ROOT/"py2rust.py")
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    converter = args.converter.resolve()
    reference = args.reference.resolve()
    rustc = args.rustc
    assert sys.version_info[:3] == (3,12,16)
    assert hashlib.sha256(reference.read_bytes()).hexdigest() == WHEEL_SHA
    env = {k:v for k,v in os.environ.items() if k not in (
        "PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE","ANSI_COLORS_DISABLED","NO_COLOR","FORCE_COLOR","TERM")}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8",LC_ALL="C")
    patterns=[{}, {"NO_COLOR":"1","FORCE_COLOR":"0","TERM":"dumb"},
              {"ANSI_COLORS_DISABLED":"1","NO_COLOR":"yes","FORCE_COLOR":"1","TERM":"dumb"},
              {"NO_COLOR":"","FORCE_COLOR":"","TERM":"xterm"}]
    refenv=env|{"PYTHONPATH":str(reference)}
    def run(cmd,cwd,environ=env):
        return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def ok(result):
        assert result.returncode==0,(result.args,result.stdout,result.stderr)
        return result

    # Synthetic text only. Random Unicode scalars exclude surrogate code points.
    rng=random.Random(119)
    alphabet = ["a","Ж","😀","\x00","\x1b","\n","\r","\t","\u0301","\uffff","\U0010ffff"]
    edge=["","ascii","Привет","😀","a\0b","\x1b[0m","\x1b[32mY\x1b[39m",
          "\n\r\t","\u0301","\uffff","\U0010ffff","x"*4095,"x"*4096,
          "Ж"*2048,"😀"*1024,"x"*4092+"😀"]
    fixtures=[PREFIX+"""def seen(x: str)->str:
    print('once')
    return x
text= 'hello'
print(C(seen(text), 'red', force_color=True))
print(T.colored(text, color='red', force_color=True))
print(C(text, force_color=True, color='red'))
print('!' + C('', 'red', force_color=True) + '?')
print(len(C('Ж', 'red', force_color=True)))
"""]
    for batch in [edge]+[[ ''.join(rng.choice(alphabet) for _ in range(rng.randrange(0,160))) for _ in range(75)] for _ in range(8)]:
        fixtures.append(PREFIX+"".join(
            f"print({('C' if i%2 else 'T.colored')}({value!r}, {('force_color=True, color=\'red\'' if i%3==0 else '\'red\', force_color=True')}),end='')\n"
            for i,value in enumerate(batch)))
    bad=[
        "C()", "C('a')", "C('a','red')", "C('a','red',force_color=False)", "C('a','red',force_color=1)",
        "C('a','Red',force_color=True)", "C('a','blue',force_color=True)",
        "C('a', (255,0,0), force_color=True)", "C('a', 'red', 'on_white', force_color=True)",
        "C('a','red',force_color=True,on_color=None)", "C('a','red',force_color=True,attrs=[])",
        "C('a','red',force_color=True,no_color=False)", "C('a','red',force_color=True,no_color=True)",
        "C('a','red',force_color=True,**{})", "C(*['a','red'],force_color=True)",
        "C(text='a',color='red',force_color=True)", "C('a','red',color='red',force_color=True)",
        "C('a','red',force_color=True,force_color=True)", "C('a',force_color=True,color='r'+'ed')",
        "color='red'\nC('a',color,force_color=True)", "flag=True\nC('a','red',force_color=flag)",
        "C(1,'red',force_color=True)", "C(1.0,'red',force_color=True)", "C(None,'red',force_color=True)",
        "C(True,'red',force_color=True)", "C(b'a','red',force_color=True)",
        "C([1],'red',force_color=True)", "f=C", "T.cprint('a','red',force_color=True)",
        "T.can_colorize(force_color=True)", "from termcolor import *", "from termcolor import fg",
        "from termcolor import colored as print", "import termcolor as __annotations__",
        "C(open('MUST_NOT_EXIST','w'),'red',force_color=True)",
    ]
    counts={"runs":0,"stdout":0,"atomic":0,"runtime":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="termcolor-reference-") as tmp:
        root=Path(tmp)
        ok(run([sys.executable,"-S","-c","from importlib.metadata import version; import termcolor; assert version('termcolor')=='3.4.0'"],root,refenv))
        def paths(n,source):
            d=root/str(n);d.mkdir();path=d/"fixture.py";path.write_text(source)
            return d,path
        for i,source in enumerate(fixtures):
            d,path=paths(i,source);rs=d/"code.rs"
            ok(run([sys.executable,converter,path,"-o",rs],d))
            originals=[ok(run([sys.executable,"-S",path],d,refenv|pattern)) for pattern in patterns]
            assert all(not x.stderr and x.stdout==originals[0].stdout for x in originals)
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                for pattern in patterns:
                    got=ok(run([exe],d,env|pattern|{"PATH":""}))
                    assert (got.stdout,got.stderr)==(originals[0].stdout,b""),(i,mode,pattern,got.stdout[:100],originals[0].stdout[:100])
                    counts["runs"]+=1;counts["stdout"]+=len(got.stdout)
        for i,statement in enumerate(bad):
            d,path=paths("bad"+str(i),PREFIX+statement+"\n");rs=d/"code.rs"
            got=run([sys.executable,converter,path],d)
            assert got.returncode!=0 and not got.stdout and b"error:" in got.stderr, (statement,got)
            got=run([sys.executable,converter,path,"-o",rs],d)
            assert got.returncode!=0 and not rs.exists() and not (d/"MUST_NOT_EXIST").exists()
            rs.write_bytes(b"old")
            got=run([sys.executable,converter,path,"-o",rs],d)
            assert got.returncode!=0 and rs.read_bytes()==b"old" and not (d/"MUST_NOT_EXIST").exists()
            counts["atomic"]+=3
        for i,text in enumerate(("x"*4097, "Ж"*2049, "😀"*1025, "a"*4094+"😀")):
            d,path=paths("err"+str(i),PREFIX+f"text={text!r}\nprint('before')\nprint(C(text,'red',force_color=True))\n")
            rs=d/"code.rs";ok(run([sys.executable,converter,path,"-o",rs],d))
            path.unlink()
            for mode,flags in [("debug",[]),("optimized",["-O"])]:
                exe=d/mode;ok(run([rustc,"--edition=2021",*flags,rs,"-o",exe],d))
                got=run([exe],d,env|{"PATH":""})
                assert got.returncode!=0 and got.stdout==b"before\n"
                assert b"ValueError: outside supported termcolor 4096-byte text subset" in got.stderr
                assert b"fixture.py:5:" in got.stderr,(i,got.stderr)
                counts["runtime"]+=1
        for i,(source,used) in enumerate((("print(1)\n",False),("import termcolor\nprint(1)\n",False),
                                         (PREFIX+"print(C('a','red',force_color=True))\n",True))):
            d,path=paths("unused"+str(i),source);got=ok(run([sys.executable,converter,path],d))
            assert (b"mod py_termcolor {" in got.stdout)==used
            counts["unused"]+=1
    print(counts,f"{len(edge)} exact boundaries/text cases, 600 randomized operations; exact CPython output from real debug/optimized Rust across 4 env combinations")

if __name__=="__main__":
    main()
