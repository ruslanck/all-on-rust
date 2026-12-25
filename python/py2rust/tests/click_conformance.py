#!/usr/bin/env python3
"""Independent native echo-to-StringIO subset vs pinned Click 8.5.1."""
import argparse
import hashlib
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
DIGEST="8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37"
PREFIX="import click as C\nfrom click import echo as E\nimport io as I\nfrom io import StringIO as S\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py")
    p.add_argument("--rustc", default="rustc")
    args=p.parse_args(); converter=args.converter.resolve(); wheel=args.reference.resolve()
    assert sys.version_info[:3]==(3,12,16) and hashlib.sha256(wheel.read_bytes()).hexdigest()==DIGEST
    env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE")}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf8", LC_ALL="C")
    reference=env|{"PYTHONPATH":str(wheel)}
    def run(cmd,cwd,environ=env):
        return subprocess.run([str(x) for x in cmd],cwd=cwd,env=environ,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def ok(result):
        assert result.returncode==0,(result.args,result.stdout[:200],result.stderr[:1000]);return result
    rng=random.Random(121)
    alphabet=["a","Ж","😀","\0","\x1b","[","0","?","/"," ","@","~","\x07","\x08","\x0b","\x0c","\r","\n","\t","\u009b","\uffff","\U0010ffff","\x1b[34m","\x1b[0m","\x1b]title\x07"]
    fixtures=[PREFIX+'''def seen(text: str)->str:
    print("seen")
    return text
b=S()
a=b
print(b.getvalue(),bool(a))
E(seen("\\x1b[31mred\\x1b[0m\\x00😀"),nl=True,file=b)
snapshot=b.getvalue()
C.echo("next",file=a,nl=True)
print(snapshot, a.getvalue(),b.getvalue()==a.getvalue())
b=I.StringIO()
E("", file=b, nl=True)
print(b.getvalue(),snapshot=="red\\x00😀\\n")
E("ignored",file=I.StringIO(),nl=True)
for i in range(3):
    if i != 1:
        E(str(i),file=b,nl=True)
print(b.getvalue())
''']
    edges=["", "hello", "Привет", "😀", "\x1b[31mRED\x1b[0m", "\x1b[", "\x1b[31", "\x1b[7;? x", "\x1b[ m", "\x1b[\x7f", "\x1b[31\x1b[0m", "\x1b]title\x07", "\u009b31m", "\x00\r\n\t", "".join(chr(i) for i in range(256)), "x"*65535, "Ж"*32767, "😀"*16383+"abc", "\x1b[0m"*16384, "\x1b["+"0"*65533]
    for batch in [edges]+[["".join(rng.choice(alphabet) for _ in range(rng.randrange(0,200))) for _ in range(75)] for _ in range(8)]:
        fixtures.append(PREFIX+"".join(f"b=S()\n{'C.echo' if i%2 else 'E'}({s!r},file=b,nl=True)\nprint(b.getvalue(),end='')\n" for i,s in enumerate(batch)))
    bad=["E('x')","E('x',file=b)","E('x',nl=True)","E('x',file=b,nl=False)","E('x',file=b,nl=1)","nl=True; E('x',file=b,nl=nl)","E('x',file=b,nl=True,color=False)","E('x',file=b,nl=True,err=True)","E('x',file=None,nl=True)","E('x',b,True)","E(message='x',file=b,nl=True)","E(*['x'],file=b,nl=True)","E('x',**{'file':b,'nl':True})","E('x',file=b,nl=True,nl=True)","E(1,file=b,nl=True)","E(b'x',file=b,nl=True)","E(True,file=b,nl=True)","E('x',file=I.BytesIO(),nl=True)","E('x',file=open('MUST_NOT_EXIST','w'),nl=True)","print(E('x',file=b,nl=True))","x=E('x',file=b,nl=True)","b.close()","b.read()","b.write('a')","b.seek(0)","b.tell()","b.getvalue(2)","b.getvalue(x=1)","print(b)","print(b==b)","print(b is b)","print(len(b))","print(isinstance(b,S))","x=S('abc')","x=S(newline='')","x=S(*[])","from click import command","from click import *","from click import echo as print","import click as __annotations__","from io import StringIO as print","__annotations__=1\nx: str='a'"]
    counts={"runs":0,"stdout":0,"atomic":0,"runtime":0,"unused":0}
    with tempfile.TemporaryDirectory(prefix="click-reference-") as temp:
        root=Path(temp)
        ok(run([sys.executable,"-S","-c","from importlib.metadata import version; import click; assert version('click')=='8.5.1'"],root,reference))
        def paths(n,src):
            d=root/str(n);d.mkdir();path=d/'fixture.py';path.write_text(src);return d,path
        for i,src in enumerate(fixtures):
            d,path=paths(i,src);rs=d/'native.rs'
            ok(run([sys.executable,converter,path,"-o",rs],d));original=ok(run([sys.executable,"-S",path],d,reference));assert not original.stderr;path.unlink()
            for mode,flags in (("debug",[]),("optimized",["-O"])):
                exe=d/mode;ok(run([args.rustc,"--edition=2021",*flags,rs,"-o",exe],d));got=ok(run([exe],d,env|{"PATH":""}))
                assert (got.stdout,got.stderr)==(original.stdout,b""),(i,mode,got.stdout[:100],original.stdout[:100]);counts['runs']+=1;counts['stdout']+=len(got.stdout)
        for i,statement in enumerate(bad):
            d,path=paths('bad'+str(i),PREFIX+"b=S()\n"+statement+"\n");rs=d/'native.rs'
            for mode in ('stdout','fresh','existing'):
                cmd=[sys.executable,converter,path];
                if mode!='stdout':cmd += ['-o',rs]
                if mode=='existing':rs.write_bytes(b'old')
                got=run(cmd,d);assert got.returncode!=0 and not got.stdout and b'error:' in got.stderr and not (d/'MUST_NOT_EXIST').exists(),(statement,mode,got)
                if mode=='fresh':assert not rs.exists()
                if mode=='existing':assert rs.read_bytes()==b'old'
                counts['atomic']+=1
        cases=[(f"E({'a'*65536!r},file=b,nl=True)",6,b'text/output subset'),(f"E({'Ж'*32769!r},file=b,nl=True)",6,b'text/output subset'),(f"E({'\x1b[0m'*16385!r},file=b,nl=True)",6,b'text/output subset'),(f"E({'x'*65535!r},file=b,nl=True)\nE('',file=b,nl=True)",7,b'stream capacity')]
        for i,(statement,line,needle) in enumerate(cases):
            d,path=paths('cap'+str(i),PREFIX+'b=S()\n'+statement+'\n');rs=d/'native.rs';ok(run([sys.executable,converter,path,'-o',rs],d));path.unlink()
            for mode,flags in (("debug",[]),("optimized",["-O"])):
                exe=d/mode;ok(run([args.rustc,'--edition=2021',*flags,rs,'-o',exe],d));got=run([exe],d,env|{'PATH':''});assert got.returncode!=0 and not got.stdout and needle in got.stderr and f'fixture.py:{line}:'.encode() in got.stderr,(i,mode,got);counts['runtime']+=1
        for i,(src,used) in enumerate((("print(1)\n",False),("import click\nprint(1)\n",False),(PREFIX+"b=S()\nprint(b.getvalue())\n",True))):
            d,path=paths('unused'+str(i),src);got=ok(run([sys.executable,converter,path],d));assert (b'mod py_click {' in got.stdout)==used;counts['unused']+=1
    print(counts,f"{len(edges)} exact edge cases +600 randomized; stdout from actual Rust debug and optimized equals pinned CPython reference")
if __name__=='__main__':main()
