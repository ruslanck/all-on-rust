#!/usr/bin/env python3
"""Compare bounded Babel 2.19.0 en_US decimal integer formatting to CPython."""
import argparse, hashlib, os, random, subprocess, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath
ROOT=Path(__file__).resolve().parents[1]
WHEEL_SHA="6d49734aed1d595b2c065d012174df8c83964692f26fc461702281634dd7555b"
MAX=10**25-1
PREFIX="""import babel.numbers
import babel.numbers as B
from babel import numbers as N
from babel.numbers import format_decimal as F
"""
FN=("babel.numbers.format_decimal","B.format_decimal","N.format_decimal","F")
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--reference",type=Path,required=True);p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 assert sys.version_info[:3]==(3,12,16) and hashlib.sha256(a.reference.read_bytes()).hexdigest()==WHEEL_SHA
 converter=a.converter.resolve()
 env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","PYTHONOPTIMIZE")}
 env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8",LC_ALL="C")
 native=env|{"PATH":""}
 def run(cmd,d,e=env):return subprocess.run([str(x) for x in cmd],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
 def ok(r):assert r.returncode==0,(r.args,r.stdout,r.stderr);return r
 fixtures=[PREFIX+"""def seen(n:int)->int:
    print("seen",n)
    return n
print(F(seen(-1234567),locale='en_US'),B.format_decimal(0,locale='en_US'))
print(N.format_decimal(9999999999999999999999999,locale='en_US'))
print(babel.numbers.format_decimal(-9999999999999999999999999,locale='en_US'))
print('число: '+F(1000000+23,locale='en_US'))
print(False and bool(F(1//0,locale='en_US')))
print(True or bool(F(1//0,locale='en_US')))
for i in range(-2,3):
    print(F(i*1000,locale='en_US'))
"""]
 exact=sorted({0,1,-1,MAX,-MAX} | {sign*(10**k+i) for sign in (-1,1) for k in range(26) for i in (-2,-1,0,1,2) if 0<=10**k+i<=MAX})
 def src(nums):return PREFIX+"".join(f"print({FN[i%4]}({n},locale='en_US'))\n" for i,n in enumerate(nums))
 for i in range(0,len(exact),50):fixtures.append(src(exact[i:i+50]))
 rng=random.Random(135)
 for i in range(8):fixtures.append(src([rng.randint(-MAX,MAX) for _ in range(100)]))
 bad=["F()","F(1)","F(1,'en_US')","F(1,locale='fr_FR')","F(1,locale='en-us')","F(1,locale=None)","F(1,locale='en_US',group_separator=False)","F(1,locale='en_US',format='#')","F(1,locale='en_US',decimal_quantization=False)","F(1,locale='en_US',numbering_system='latn')","F(number=1,locale='en_US')","F(*[1],locale='en_US')","F(1,**{'locale':'en_US'})","F(True,locale='en_US')","F(1.0,locale='en_US')","F('1',locale='en_US')","F(None,locale='en_US')","F(b'1',locale='en_US')","F([1],locale='en_US')","F(1j,locale='en_US')","f=F","B.format_currency(1,'USD',locale='en_US')","from babel.numbers import *","from babel.numbers import format_currency","from babel import format_decimal","import babel as M","import babel.numbers as print","from babel.numbers import format_decimal as __annotations__","import babel.numbers as _private","F(open('MUST_NOT_EXIST','w'),locale='en_US')","loc='en_US'\nF(1,locale=loc)","from decimal import getcontext\ngetcontext().prec=10\nF(1,locale='en_US')","__annotations__=1\nx: str=F(1,locale='en_US')"]
 counts=dict(runs=0,stdout=0,atomic=0,runtime=0,unused=0)
 with tempfile.TemporaryDirectory(prefix="babel-reference-") as tmp:
  root=Path(tmp);ref=root/"reference";ref.mkdir()
  with zipfile.ZipFile(a.reference) as z:
   for m in z.infolist():
    n=PurePosixPath(m.filename);assert n.parts and not n.is_absolute() and ".." not in n.parts and not m.is_dir() and m.file_size<60_000_000
    assert not n.name.endswith((".pth",".so",".pyd",".dll"))
    dst=ref.joinpath(*n.parts);dst.parent.mkdir(parents=True,exist_ok=True);assert not dst.exists();dst.write_bytes(z.read(m))
  re=env|{"PYTHONPATH":str(ref)}
  ok(run([sys.executable,"-S","-c","from importlib.metadata import version; from decimal import getcontext; from babel.numbers import format_decimal; assert version('Babel')=='2.19.0' and getcontext().prec==28 and format_decimal(-1234,locale='en_US')=='-1,234'"],root,re))
  def paths(i,source):
   d=root/str(i);d.mkdir();path=d/"fixture.py";path.write_text(source);return d,path
  def translate(i,source):
   d,path=paths(i,source);rs=d/"code.rs";ok(run([sys.executable,converter,path,"-o",rs],d));return d,path,rs
  for i,s in enumerate(fixtures):
   d,path,rs=translate(i,s);want=ok(run([sys.executable,"-S",path],d,re));assert not want.stderr;path.unlink()
   for mode,flags in [("debug",[]),("opt",["-O"])]:
    exe=d/mode;ok(run([a.rustc,"--edition=2021",*flags,rs,"-o",exe],d));got=ok(run([exe],d,native))
    assert (got.stdout,got.stderr)==(want.stdout,b""),(mode,s[:200],got.stdout[:200],want.stdout[:200]);counts["runs"]+=1;counts["stdout"]+=len(got.stdout)
  for i,s in enumerate(bad):
   d,path=paths("bad"+str(i),PREFIX+s+"\n");rs=d/"code.rs"
   for mode in range(3):
    if mode==2:rs.write_bytes(b"old")
    got=run([sys.executable,converter,path]+(["-o",rs] if mode else []),d)
    assert got.returncode and not got.stdout and b"error:" in got.stderr and not (d/"MUST_NOT_EXIST").exists(),(s,got)
    assert (rs.read_bytes()==b"old") if mode==2 else not rs.exists()
    counts["atomic"]+=1
  for i,n in enumerate([MAX+1,-MAX-1,10**26-1,-10**26+1,2**127-1,-2**127]):
   s=PREFIX+f"""def seen(x:int)->int:
    print("seen",x)
    return x
print(F(seen({n}),locale='en_US'))
"""
   d,path,rs=translate("err"+str(i),s)
   # Reference default precision failures for these exact inputs.
   want=run([sys.executable,"-S",path],d,re);assert want.returncode and b"decimal.InvalidOperation" in want.stderr,(n,want)
   path.unlink()
   for mode,flags in [("debug",[]),("opt",["-O"])]:
    exe=d/mode;ok(run([a.rustc,"--edition=2021",*flags,rs,"-o",exe],d));got=run([exe],d,native)
    assert got.returncode and got.stdout==want.stdout and b"magnitude exceeds subset limit 10**25-1" in got.stderr,(n,got)
    counts["runtime"]+=1
  d,path=paths("plain","print(1)\n");baseline=ok(run([sys.executable,converter,path],d)).stdout
  for i,imp in enumerate(["import babel.numbers","import babel.numbers as B","from babel import numbers as N","from babel.numbers import format_decimal as F"]):
   path.write_text(imp+"\nprint(1)\n");got=ok(run([sys.executable,converter,path],d));assert got.stdout==baseline and b"mod py_babel" not in got.stdout;counts["unused"]+=1
 print(counts,f"{len(exact)} boundaries,800 randomized values; exact CPython output from actual debug/optimized Rust")
if __name__=="__main__":main()
