"""Pinned Dask immutable deferred integer addition, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('dask-2026.11.0-py3-none-any.whl', '3d826d9448c6834ccd1e0a9c932caa249e5a138aee254db791a0153c0a357f6d'), ('click-8.5.1-py3-none-any.whl', '8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37'), ('cloudpickle-3.1.3-py3-none-any.whl', '1654f4f18e416447210a63c5c25a135d65a292156aa5fa519dfa4baf7726dddb'), ('fsspec-2026.9.0-py3-none-any.whl', '8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f'), ('packaging-26.2-py3-none-any.whl', '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e'), ('partd-1.4.2-py3-none-any.whl', '978e4ac767ec4ba5b86c6eaa52e5a2a3bc748a2ca839e8cc798f1cc6ce6efb0f'), ('pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', '16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426'), ('toolz-1.2.0-py3-none-any.whl', '890f820b1cb8152785aaf9386d8707770110809035800985ca65cb24ce1120ef'), ('locket-1.0.0-py2.py3-none-any.whl', 'b6c819a722f7b6bd955b80781788e4a66a55628b858d347536b7e81325a3a5e3')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import dask as D\nimport dask\nfrom dask import delayed as L\n'
REJECTS=['def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute())\n', "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute(scheduler='threads'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute(scheduler='processes'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute(scheduler='sync'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute('synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute(scheduler='synchronous',optimize_graph=False))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc, pure=True)(4).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(x=4).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(True).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(1.0).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(1000001).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(-1000001).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(--1).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nv=4\nprint(L(inc)(v).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(1+2).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(open('MUST_NOT_EXIST','w').write('x')).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)().compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(1,2).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(lambda x:x)(1).compute(scheduler='synchronous'))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(abs)(1).compute(scheduler='synchronous'))\n", 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a)\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(bool(a))\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a==a)\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a is a)\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a.key)\n', 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a.persist())\n', "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a.compute(scheduler='threads'))\n", 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nprint(a+1)\n', "def f(x:int)->int:\n return x*2\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int)->int:\n return 1+x\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int)->int:\n return x+1000001\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int)->int:\n return x+True\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int)->int:\n y=x+1\n return y\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int,y:int)->int:\n return x+y\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:float)->float:\n return x+1.0\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int,/)->int:\n return x+1\nprint(L(f)(1).compute(scheduler='synchronous'))\n", "def f(x:int)->int:\n return x+x\nprint(L(f)(1).compute(scheduler='synchronous'))\n", 'from dask import compute\nprint(1)\n', 'import dask as int\nprint(1)\n', 'from dask import *\nprint(1)\n', "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\n__builtins__=1\nprint(L(inc)(4).compute(scheduler='synchronous'))\n", 'def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\n__annotations__=L(inc)(4)\nprint(1)\n', "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\ns='synchronous'\nprint(L(inc)(4).compute(scheduler=s))\n", "def inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\nprint(L(inc)(4).compute(scheduler='synchronous',num_workers=1))\n"]
GOLDEN="import dask as D\nimport dask\nfrom dask import delayed as L\ndef inc(x:int)->int:\n return x+1\ndef plus(v:int)->int:\n return v+-1000000\na=L(inc)(4)\nb=a\nprint(a.compute(scheduler='synchronous'),b.compute(scheduler='synchronous'))\na=D.delayed(plus)(-1000000)\nprint(a.compute(scheduler='synchronous'),b.compute(scheduler='synchronous'))\nprint(dask.delayed(inc)(+1000000).compute(scheduler='synchronous'))\nprint(D.delayed(plus)(1000000).compute(scheduler='synchronous'))\n"
GOLDEN_EXPECTED=b'5 5\n-2000000 5\n1000001\n0\n'
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True)
 names=("dask","click","cloudpickle","fsspec","packaging","partd","pyyaml","toolz","locket")
 for name in names:p.add_argument("--"+name+"-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 refs=[getattr(a,name+"_reference_dir").resolve() for name in names]
 for (wheel,pin),ref in zip(PINS,refs):verify(a.wheel_dir.resolve()/wheel,ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 refenv={"PYTHONPATH":os.pathsep.join(map(str,refs)),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
 r=random.Random(252);docs=[(-1000000,[-1000000,-1,0,1,1000000]),(1000000,[-1000000,-1,0,1,1000000]),(0,[-1000000,0,1000000])]
 for i in range(64):
  docs.append((r.randrange(-1000000,1000001),[r.randrange(-1000000,1000001) for _ in range(8)]))
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-dask-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import dask,click,cloudpickle,fsspec,packaging,partd,yaml,toolz,locket,sys,importlib.metadata as md;mods=(dask,click,cloudpickle,fsspec,packaging,partd,yaml,toolz,locket);names=['dask','click','cloudpickle','fsspec','packaging','partd','PyYAML','toolz','locket'];assert all(p in m.__file__ for p,m in zip(sys.argv[1:],mods));assert [md.version(n) for n in names]==['2026.11.0','8.5.1','3.1.3','2026.9.0','26.2','1.4.2','6.0.5','1.2.0','1.0.0'] and sys.version_info[:3]==(3,12,16)",*refs],refenv))
  cases=[(GOLDEN,True)]
  for k in range(0,len(docs),8):
   code=HEADER
   for i,(delta,values) in enumerate(docs[k:k+8],k):
    code+=f"def f{i}(x:int)->int:\n return x+{delta}\n"
   for i,(delta,values) in enumerate(docs[k:k+8],k):
    ctor=("L","D.delayed","dask.delayed")[i%3]
    for j,x in enumerate(values):
     if j%2:code+=f"print({ctor}(f{i})({x}).compute(scheduler='synchronous'))\n"
     else:code+=f"t={ctor}(f{i})({x})\na=t\nprint(t.compute(scheduler='synchronous'),a.compute(scheduler='synchronous'))\n"
   cases.append((code,False))
  cases.append((HEADER+"def f(x:int)->int:\n return x + +1\nprint(L(f)(-0).compute(scheduler='synchronous'))\n",False))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_dask" in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    if golden:assert expected==GOLDEN_EXPECTED
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.split())
  for s in REJECTS:
   src.write_text(HEADER+s)
   for mode in ("stdout","absent","existing"):
    rust.unlink(missing_ok=True)
    if mode=="existing":rust.write_bytes(b"UNCHANGED")
    q=run([sys.executable,converter,src]+([] if mode=="stdout" else ["-o",rust]));assert q.returncode!=0 and not q.stdout and b"error:" in q.stderr and b"Traceback" not in q.stderr
    if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
    else:assert not rust.exists()
    assert not (d/"MUST_NOT_EXIST").exists();atomics+=1
  src.write_text("print(1)\n");expected=ok(run([sys.executable,converter,src])).stdout
  for decl in ("import dask\n","import dask as D\n","from dask import delayed as L\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_dask" not in got;inert+=1
 print(f"PASS {len(docs)+1} pinned callback groups + golden, {bins} actual debug+opt binaries/{projections} exact int projections, {total} stdout bytes SHA{digest.hexdigest()}, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
