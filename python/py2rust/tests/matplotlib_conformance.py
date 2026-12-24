#!/usr/bin/env python3
"""Offline geometry differential: installed Matplotlib 3.10.8 vs native SVG.

No dependency in the translator or generated program. This dedicated reference
suite requires the pinned CPython and Matplotlib versions already installed.
"""
import os
from pathlib import Path
import random
import re
import subprocess as sp
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RUSTC = os.environ.get("RUSTC", "rustc")
PREFIX = "import matplotlib.pyplot as P\n"
NS = {"s": "http://www.w3.org/2000/svg"}
TOLERANCE = 0.0001


def run(args, cwd, native=False, extra=None):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    if native:
        env["PATH"] = ""
    if extra:
        env.update(extra)
    return sp.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)


def checked(result):
    assert result.returncode == 0, (result.args, result.stderr.decode(errors="replace")[-4000:])


def points(path):
    tokens = path.attrib["d"].split()
    assert len(tokens)%3==0 and tokens[0]=="M"
    assert all(c=="L" for c in tokens[3::3]), tokens[:15]
    return [(float(tokens[i+1]),float(tokens[i+2])) for i in range(0,len(tokens),3)]


def geometry(file, reference):
    raw = file.read_bytes()
    if not reference:
        assert len(raw) < 65536 and b"<!DOCTYPE" not in raw and b"<script" not in raw
    root=ET.fromstring(raw)
    assert [float(x) for x in root.attrib["viewBox"].split()]==[0,0,460.8,345.6]
    assert root.attrib['width']=='460.8pt' and root.attrib['height']=='345.6pt'
    lines=[p for p in root.findall('.//s:path',NS) if re.search(r"stroke:\s*#1f77b4(?:;|$)",p.attrib.get('style',''))]
    assert len(lines)==1, [p.attrib for p in lines]
    line=lines[0]
    if not reference:
        assert line.attrib['id']=='data-line' and 'stroke-width: 1.5' in line.attrib['style']
    cid=re.fullmatch(r'url\(#([^\)]+)\)',line.attrib['clip-path']).group(1)
    rect=root.find(f".//s:clipPath[@id='{cid}']/s:rect",NS)
    for name,val in zip(('x','y','width','height'),(57.6,41.472,357.12,266.112)):
        assert abs(float(rect.attrib[name])-val)<1e-8
    return points(line)


def main():
    assert sys.version_info[:3]==(3,12,16)
    rng=random.Random(20261224)
    xs=[rng.randint(-10000,10000) for _ in range(127)]
    ys=[rng.randint(-10000,10000)/10 for _ in range(127)]
    fixtures = [
        "import matplotlib.pyplot\nmatplotlib.pyplot.plot([0,2,4],[1,5,2])\nmatplotlib.pyplot.savefig('out.svg')\n",
        "from matplotlib import pyplot as plt\nplt.plot((4.5,2,2,-1),(0,-3.75,-3.75,2))\nplt.savefig('out.svg')\n",
        "from matplotlib.pyplot import plot as F, savefig as S\nF([2,2,2],[0,0,0])\nS('out.svg')\n",
        "P.plot([-1,-1],[0.000001,0.000001])\nP.savefig('out.svg')\n",
        "P.plot([1e-310,1e-310], [-1e-310,-1e-310])\nP.savefig('out.svg')\n",
        "P.plot([0,0,0],[-1000000.0,1000000,0.125])\nP.savefig('out.svg')\n",
        "P.plot([999999,1000000],[0,0.000001])\nP.savefig('out.svg')\n",
        f"P.plot({xs!r}, {ys!r})\nP.savefig('out.svg')\n",
        """from heapq import heappop, heappush
xs = [1,3,5]
P.plot(xs,[heappop(xs),9])
heappush(xs,11)
print(xs)
P.savefig('out.svg')
""",
        """def tap(value: int) -> int:
    print(value)
    return value
x: int = 3
P.plot([tap(x),tap(1)],[tap(9),tap(2)])
x = 42
print(x)
P.savefig('out.svg')
""",
        """from random import Random
P.plot((0.0,1.0,2.0), (Random(1).random(),Random(3).random(),Random(5).random()))
P.savefig('out.svg')
""",
    ]
    bad = ["P.plot([0,1],[1,2])", "P.savefig('out.svg')", "P.savefig('out.svg'); P.plot([0,1],[1,2])",
           "P.plot([0,1],[1,2]); P.plot([0,1],[1,2]); P.savefig('out.svg')",
           "P.plot([0,1],[1,2]); P.savefig('out.svg'); P.savefig('out.svg')", "P.show()", "P.close()", "P.figure()",
           "P.plot([0,1]); P.savefig('out.svg')", "P.plot([0,1],[1,2],'r'); P.savefig('out.svg')",
           "P.plot([0,1],[1,2],color='red'); P.savefig('out.svg')", "P.plot(x=[0,1],y=[1,2]); P.savefig('out.svg')",
           "P.plot([True,1],[1,2]); P.savefig('out.svg')", "P.plot(['a','b'],[1,2]); P.savefig('out.svg')",
           "P.plot([1j,2j],[1,2]); P.savefig('out.svg')", "P.plot([],[]); P.savefig('out.svg')",
           "P.plot([0],[1,2]); P.savefig('out.svg')", "P.plot([0,1],1); P.savefig('out.svg')",
           "P.plot([0,1],range(2)); P.savefig('out.svg')", "P.plot(*[[0,1],[1,2]]); P.savefig('out.svg')",
           "P.plot([0,1],[1,2]); P.savefig('test.svg')", "P.plot([0,1],[1,2]); P.savefig('./out.svg')",
           "P.plot([0,1],[1,2]); P.savefig('../out.svg')", "P.plot([0,1],[1,2]); P.savefig('/tmp/out.svg')",
           "P.plot([0,1],[1,2]); P.savefig('out.svg',dpi=60)",
           "P.plot([0,1],[1,2]); P.savefig(fname='out.svg')", "P.plot([0,1],[1,2]); P.savefig()",
           "P.plot([0,1],[1,2]); P.savefig('out' + '.svg')", "line=P.plot([0,1],[1,2])",
           "P.plot([0,1],[1,2]); out=P.savefig('out.svg')", "func=P.plot", "from matplotlib import plot",
           "from matplotlib import colors", "from matplotlib.pyplot import figure", "from matplotlib.pyplot import *",
           "import matplotlib", "import matplotlib.colors as C", "P=1", "from matplotlib import pyplot as print",
           "if True: P.plot([0,1],[1,2]); P.savefig('out.svg')",
           "def f()->None: P.plot([0,1],[1,2]); P.savefig('out.svg')",
           "for i in range(2): P.plot([0,1],[1,2]); P.savefig('out.svg')",
           f"P.plot({list(range(128))!r},{list(range(128))!r}); P.savefig('out.svg')",
           "P.plot([0,1],[1,2]); P.savefig('out.svg'); P.close()"]
    runtime_bad = [
        ("P.plot([0,1],[1,2,3]); P.savefig('out.svg')",b"same number of points"),
        ("x=[0]; P.plot(x,[1,2]); P.savefig('out.svg')",b"requires 2..127 points"),
        (f"x={list(range(128))!r}; P.plot(x,x); P.savefig('out.svg')",b"requires 2..127 points"),
        ("P.plot([0,1000001],[1,2]); P.savefig('out.svg')",b"coordinates must be finite"),
        ("P.plot([-1000001,0],[1,2]); P.savefig('out.svg')",b"coordinates must be finite"),
        ("P.plot([0.0,1e-7],[1,2]); P.savefig('out.svg')",b"nonconstant axis span is too small"),
        ("P.plot([999999.5,1000000.0],[1,2]); P.savefig('out.svg')",b"nonconstant axis span is too small"),
        ("P.plot([0,1],[1,2]); x=1/0; P.savefig('out.svg')",b"division by zero"),
    ]
    total=0; observed=0; max_delta=0.0
    with tempfile.TemporaryDirectory() as d:
        path=Path(d); inp=path/"case.py"; rust=path/"case.rs"; binary=path/("binary.exe" if os.name=="nt" else "binary")
        reference_dir=path/"reference";reference_dir.mkdir(); isolate=path/"isolated";isolate.mkdir()
        mplconfig=path/"mplconfig";mplconfig.mkdir();cache=path/"cache";cache.mkdir()
        oracle_env={"MPLCONFIGDIR":str(mplconfig),"MPLBACKEND":"Agg","XDG_CACHE_HOME":str(cache),"PYTHONUTF8":"1"}
        command=("import matplotlib,runpy,sys; assert matplotlib.__version__=='3.10.8'; "
                 "matplotlib.rcdefaults(); matplotlib.use('Agg',force=True); runpy.run_path(sys.argv[1],run_name='__main__')")
        for code in fixtures:
            inp.write_text(PREFIX+code)
            ref=reference_dir/"out.svg";ref.unlink(missing_ok=True)
            py=run([sys.executable,"-I","-c",command,str(inp)],reference_dir,extra=oracle_env);checked(py)
            expected=geometry(ref,True); observed+=len(expected)
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(rust)],path))
            inp.unlink();assert not (path/'out.svg').exists()
            assert b"mod py_matplotlib {" in rust.read_bytes()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(rust),"-o",str(binary)],path))
                for env in ({}, {"MPLBACKEND":"INVALID","MPLCONFIGDIR":"does_not_exist"}):
                    out=isolate/"out.svg";out.unlink(missing_ok=True)
                    actual=run([str(binary)],isolate,True,env);checked(actual)
                    assert actual.stdout==py.stdout and not actual.stderr
                    got=geometry(out,False);assert len(got)==len(expected),(code,len(got),len(expected))
                    delta=max(abs(x-y) for a,b in zip(got,expected) for x,y in zip(a,b))
                    max_delta=max(max_delta,delta)
                    assert delta<=TOLERANCE,(code,delta,got[:4],expected[:4])
                    total+=len(got)
                    out.unlink()
        for statement in bad:
            inp.write_text(PREFIX+statement+"\n")
            for mode in ("stdout","new","old"):
                rust.unlink(missing_ok=True)
                if mode=="old":rust.write_bytes(b"// preserved\n")
                conv=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)]+([] if mode=="stdout" else ["-o",str(rust)]),path)
                assert conv.returncode and not conv.stdout and b"case.py:2:" in conv.stderr,(statement,conv.stderr)
                if mode=="old":assert rust.read_bytes()==b"// preserved\n"
                else: assert not rust.exists()
                assert not (path/'out.svg').exists()
        for statement,token in runtime_bad:
            inp.write_text(PREFIX+statement+"\n")
            checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(rust)],path));inp.unlink()
            for opt in ([],["-O"]):
                checked(run([RUSTC,"--edition=2021",*opt,str(rust),"-o",str(binary)],path))
                actual=run([str(binary)],isolate,True)
                assert actual.returncode==1 and not actual.stdout and b"case.py:2:" in actual.stderr,(statement,actual.stderr)
                assert token in actual.stderr and not (isolate/'out.svg').exists(),(statement,actual.stderr)
        # Save only to a new name. Never modify a victim or wait on a FIFO.
        inp.write_text(PREFIX+"P.plot([0,1],[2,1]); P.savefig('out.svg')\n")
        checked(run([sys.executable,str(ROOT/"py2rust.py"),str(inp),"-o",str(rust)],path));inp.unlink()
        victims=0
        for opt in ([],["-O"]):
            checked(run([RUSTC,"--edition=2021",*opt,str(rust),"-o",str(binary)],path))
            out=isolate/"out.svg"; victim=isolate/"victim"; victim.write_bytes(b"KEEP")
            modes=["regular","directory"] + (["symlink","dangling","hardlink","fifo"] if os.name=="posix" else [])
            for mode in modes:
                if mode=="regular":out.write_bytes(b"ORIGINAL")
                elif mode=="directory":out.mkdir()
                elif mode=="symlink":out.symlink_to(victim)
                elif mode=="dangling":out.symlink_to(isolate/"missing")
                elif mode=="hardlink":os.link(victim,out)
                elif mode=="fifo":os.mkfifo(out)
                actual=run([str(binary)],isolate,True)
                assert actual.returncode==1 and b"requires a new exclusive out.svg" in actual.stderr and b"case.py:2:" in actual.stderr
                assert victim.read_bytes()==b"KEEP" and not (isolate/"missing").exists()
                if mode=="regular":assert out.read_bytes()==b"ORIGINAL"
                if mode=="directory":out.rmdir()
                else:out.unlink()
                victims+=1
            victim.unlink()
        for source in ("print(7)\n", PREFIX+"print(7)\n", "from matplotlib.pyplot import plot, savefig\nprint(7)\n"):
            inp.write_text(source)
            actual=run([sys.executable,str(ROOT/"py2rust.py"),str(inp)],path);checked(actual)
            assert b"mod py_matplotlib {" not in actual.stdout
    print(f"{len(fixtures)} actual CLI figures, {observed} Matplotlib vertices, {total} native vertices, maximum coordinate error {max_delta:.9g} SVG pt; {len(bad)*3} atomic rejections; {len(runtime_bad)*2} runtime failures without output; {victims} protected existing names; 3 unused imports")


if __name__ == "__main__":
    main()
