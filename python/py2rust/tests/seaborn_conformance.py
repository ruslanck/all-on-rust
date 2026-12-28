"""Pinned seaborn bounded fixed DEEP RGB, native normalized channel parity."""
import argparse,hashlib,os,subprocess,sys,tempfile,zipfile,struct
from pathlib import Path
PINS=[('contourpy-1.3.3-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '4d00e655fcef08aba35ec9610536bfe90267d7ab5ba944f7032549c55a146da1'), ('cycler-0.12.1-py3-none-any.whl', '85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30'), ('fonttools-4.61.1-cp312-cp312-manylinux1_x86_64.manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_5_x86_64.whl', '10d88e55330e092940584774ee5e8a6971b01fc2f4d3466a1d6c158230880796'), ('kiwisolver-1.4.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl', 'f6008a4919fdbc0b0097089f67a1eb55d950ed7e90ce2cc3e640abadd2757a04'), ('matplotlib-3.10.8-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl', '3ab4aabc72de4ff77b3ec33a6d78a68227bf1123465887f9905ba79184a1cc04'), ('pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca'), ('seaborn-0.13.2-py3-none-any.whl', '636f8336facf092165e27924f223d3c62ca560b1f2bb5dff7ab7fad265361987'), ('numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl', '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507'), ('pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl', 'fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045'), ('packaging-26.2-py3-none-any.whl', '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e'), ('python_dateutil-2.9.0.post0-py2.py3-none-any.whl', 'a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427'), ('six-1.17.0-py2.py3-none-any.whl', '4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274'), ('pyparsing-3.3.4-py3-none-any.whl', '908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import seaborn as S\nimport seaborn\nfrom seaborn import color_palette as C\n'
GOLDEN="import seaborn as S\nimport seaborn\nfrom seaborn import color_palette as C\na=C('deep', n_colors=3)\nb=a\nprint(len(a),len(b[-1]))\nprint(a[0][0],b[1][1],b[-1][-1])\nprint(len(S.color_palette('deep',n_colors=3)))\nprint(seaborn.color_palette('deep',n_colors=3)[2][0])\n"
EXPECTED=b'3 3\n0.2980392156862745 0.5176470588235295 0.40784313725490196\n3\n0.3333333333333333\n'
REJECTS=["print(C('bright',n_colors=3))\n", "print(len(C('deep',n_colors=2)))\n", "print(len(C('deep',n_colors=True)))\n", "print(len(C('deep',n_colors=3.0)))\n", "print(len(C('deep',n_colors=+3)))\n", "print(len(C('deep',3)))\n", "print(len(C('deep')))\n", "print(len(C('deep',n_colors=3,desat=1)))\n", "print(len(C('deep',n_colors=3,as_cmap=False)))\n", "print(len(C(palette='deep',n_colors=3)))\n", "n=3\nprint(len(C('deep',n_colors=n)))\n", "p='deep'\nprint(len(C(p,n_colors=3)))\n", "a=C('deep', n_colors=3)\nprint(a)\n", "a=C('deep', n_colors=3)\nprint(a[0])\n", "a=C('deep', n_colors=3)\nprint(a[0][True])\n", "a=C('deep', n_colors=3)\nprint(a[0][1.0])\n", "a=C('deep', n_colors=3)\nprint(a[0][16])\n", "a=C('deep', n_colors=3)\nprint(a[-17][0])\n", "a=C('deep', n_colors=3)\ni=1\nprint(a[i][0])\n", "a=C('deep', n_colors=3)\nprint(a[0][0:1])\n", "a=C('deep', n_colors=3)\nprint(a[0:1][0])\n", "a=C('deep', n_colors=3)\nprint(a[0,0])\n", "a=C('deep', n_colors=3)\na[0]=1\n", "a=C('deep', n_colors=3)\na[0][0]=1.0\n", "a=C('deep', n_colors=3)\nprint(bool(a))\n", "a=C('deep', n_colors=3)\nprint(a==a)\n", "a=C('deep', n_colors=3)\nprint(a is a)\n", "a=C('deep', n_colors=3)\na.append(1)\n", "a=C('deep', n_colors=3)\nprint(a.as_hex())\n", "a=C('deep', n_colors=3)\nprint(a.shape)\n", "a=C('deep', n_colors=3)\nprint(len(a[0][0]))\n", "__builtins__=C('deep', n_colors=3)\n", "__annotations__=C('deep', n_colors=3)\n", 'from seaborn import heatmap\nprint(1)\n', 'import seaborn as len\nprint(1)\n', 'from seaborn import *\nprint(1)\n', "print(len(C('deep',n_colors=open('MUST_NOT_EXIST','w').write('x'))))\n", "__builtins__=1\nprint(len(C('deep', n_colors=3)))\n", "len=1\nprint(len(C('deep', n_colors=3)))\n", "def f()->float:\n return C('deep', n_colors=3)[0][0]\nprint(f())\n"]
VERSIONS=[('seaborn','0.13.2'),('matplotlib','3.10.8'),('numpy','2.5.5'),('pandas','3.1.2'),('contourpy','1.3.3'),('cycler','0.12.1'),('fonttools','4.61.1'),('kiwisolver','1.4.9'),('Pillow','13.0.0'),('pyparsing','3.3.4'),('packaging','26.2'),('python-dateutil','2.9.0.post0'),('six','1.17.0')]
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True,action="append")
 p.add_argument("--seaborn-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.seaborn_reference_dir.resolve()
 for wheel,pin in PINS:
  matches=[d.resolve()/wheel for d in a.wheel_dir if (d/wheel).is_file()]
  assert len(matches)==1,(wheel,matches);verify(matches[0],ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 with tempfile.TemporaryDirectory(prefix="aor-seaborn-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MPLCONFIGDIR":str(d/"mpl"),"XDG_CACHE_HOME":str(d/"cache"),"MPLBACKEND":"Agg"}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import seaborn,matplotlib,numpy,pandas,sys,importlib.metadata as md;assert all(sys.argv[1] in m.__file__ for m in (seaborn,matplotlib,numpy,pandas));assert sys.version_info[:3]==(3,12,16);assert all(md.version(n)==v for n,v in "+repr(VERSIONS)+")",ref],refenv))
  cases=[(GOLDEN,True)]
  for alias in ("C","S.color_palette","seaborn.color_palette"):
   c=HEADER+f"a={alias}('deep',n_colors=3)\nb=a\na={alias}('deep',n_colors=3)\nprint(len(a),len(b))\n"
   for i in range(-3,3):
    c+=f"print(len(b[{i}]))\n"
    for j in range(-3,3):c+=f"print(b[{i}][{j}])\n"
   cases.append((c,False))
  c=HEADER
  for i in range(-3,3):
   for j in range(-3,3):c+=f"print(C('deep',n_colors=3)[{i}][{j}])\n"
  c+="print(len(C('deep',n_colors=3)[+1]),C('deep',n_colors=3)[-0][+0])\n"
  cases.append((c,False))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_seaborn" in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    if golden:assert expected==EXPECTED
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  for expr,error in [(f"print(C('deep',n_colors=3)[{i}][0])",b"IndexError: list index out of range") for i in (3,-4)]+[(f"print(C('deep',n_colors=3)[0][{i}])",b"IndexError: tuple index out of range") for i in (3,-4)]+[(f"print(len(C('deep',n_colors=3)[{i}]))",b"IndexError: list index out of range") for i in (3,-4)]:
   src.write_text(HEADER+expr+"\n");q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and q.stderr.splitlines()[-1]==error
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and error in z.stderr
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
  for decl in ("import seaborn\n","import seaborn as S\n","from seaborn import color_palette as C\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_seaborn" not in got;inert+=1
 print(f"PASS {len(cases)} bounded palette source groups, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 6 exact reference bounds errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
