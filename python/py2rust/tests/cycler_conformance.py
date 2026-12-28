"""Reference-only synthetic cycler 0.12.1 literal string cycle projections."""
import argparse,hashlib,json,os,pathlib as P,random,subprocess as sp,sys,tempfile
PIN='85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30'
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--reference',required=True,type=P.Path)
 ap.add_argument('--converter',default=P.Path(__file__).resolve().parents[1]/'py2rust.py',type=P.Path)
 ap.add_argument('--rustc',default='rustc')
 args=ap.parse_args();wheel=args.reference.resolve();conv=args.converter.resolve()
 assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
 assert wheel.name=='cycler-0.12.1-py3-none-any.whl' and hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
 env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
 env.update(PYTHONDONTWRITEBYTECODE='1',LC_ALL='C.UTF-8',PYTHONUTF8='1')
 refenv=env|{'PYTHONPATH':str(wheel)}
 native={'PATH':'/nonexistent','LC_ALL':'C.UTF-8'}
 H='import cycler\nimport cycler as C\nfrom cycler import cycler as make\nfrom cycler import cycler as gen\n'
 rng=random.Random(259);stats=dict(runs=0,bytes=0,atomic=0,runtime=0,unused=0)
 def run(argv,d,e=env):return sp.run(list(map(str,argv)),cwd=d,env=e,capture_output=True,timeout=140,stdin=sp.DEVNULL)
 with tempfile.TemporaryDirectory() as td:
  d=P.Path(td)
  ver=run([sys.executable,'-S','-c','import cycler,importlib.metadata as m;assert cycler.__version__==m.version("cycler")=="0.12.1";print(cycler.__file__)'],d,refenv)
  assert ver.returncode==0 and ver.stdout.decode().strip()==str(wheel/'cycler/__init__.py'),ver.stderr
  src=d/'t.py';rs=d/'t.rs';binary=d/'t'
  def both(s,error=None):
   src.write_text(H+s);r=run([sys.executable,conv,src,'-o',rs],d);assert r.returncode==0,r.stderr
   assert b'mod py_cycler' in rs.read_bytes()
   refout=run([sys.executable,'-S',src],d,refenv)
   if error is None:assert refout.returncode==0 and not refout.stderr,refout.stderr
   else:assert refout.returncode!=0 and error in refout.stderr,refout.stderr
   for flags in ([],['-O']):
    r=run([args.rustc,'--edition=2021',*flags,rs,'-o',binary],d);assert r.returncode==0,r.stderr
    got=run([binary],d,native)
    if error is None:
     assert (got.returncode,got.stdout,got.stderr)==(refout.returncode,refout.stdout,refout.stderr),(got,refout)
     stats['runs']+=1;stats['bytes']+=len(got.stdout)
    else:
     assert got.returncode!=0 and error in got.stderr and got.stdout==refout.stdout,(got,refout)
     stats['runtime']+=1
  both('''x=make("color",["r","r","g"])
alias=x
print(x,len(x),bool(x))
for row in alias:
    print(row,row["color"],len(row),bool(row),str(row))
    if row["color"]=="r":
        continue
    break
last=row
for row in gen("color",[]):
    print("never")
print(last,row)
for row in cycler.cycler("color",["v"]):
    print(row)
for outer in C.cycler("k",["a","b"]):
    for inner in alias:
        print(outer["k"],inner["color"])
        break
print(str(gen("",[])),bool(gen("",[])))
for item in x:
    x=make("color",["changed"])
    print(item["color"])
print(x,alias)
for item in alias:
    print(item)
''')
  keys=['', 'Z','a','A','a b','a'*128,chr(39),chr(34),chr(92),chr(39)+chr(34)+chr(92)]
  for i in range(3):
   lines=[]
   for j in range(30):
    key=rng.choice(keys);values=[rng.choice(keys) for _ in range(rng.randrange(0,8))]
    lines.append(f'x=make({key!r},{values!r})')
    lines.append('print(x,len(x),bool(x))')
    lines.append('for row in x:')
    lines.append(f'    print(row,row[{key!r}],len(row),bool(row))')
   both('\n'.join(lines)+'\n')
  values=['r','g']*2048
  both(f'x=make("color",{values!r})\nprint(len(x))\nfor row in x:\n    print(row["color"])\n')
  both('print("before")\nfor row in make("color",["r"]):\n    print(row["missing"])\n',b"KeyError: 'missing'")
  both('for row in make("",[""]):\n    print(row[\'a"b\'])\n',b"""KeyError: 'a"b'""")
  rejects=[
    'print(make())','print(make("color"))','print(make(color=["r"]))','print(make("color",["r"],x=[]))',
    'print(make("color",["r"],[]))','print(make("color",("r",)))','print(make("color","rgb"))',
    'print(make(1,["r"]))','print(make("é",["r"]))','print(make("color",["é"]))','print(make("color",[1]))',
    'print(make("color",[True]))','print(make("color",[None]))','print(make("color",[["r"]]))',
    'print(make("color",[open("MUST_NOT_EXIST","w")]))','print(make("color",[*[]]))',
    'print(make("color",["r"])[0])','print(make("color",["r"])[:])','print(list(make("color",["r"])))',
    'print(iter(make("color",["r"])))','print(make("color",["r"]).keys)','print(make("color",["r"]).by_key())',
    'print(make("color",["r"])+make("other",["a"]))','print(make("color",["r"])*2)',
    'print(make("color",["r"])==make("color",["r"]))','print(make("color",["r"]) is make("color",["r"]))',
    'from cycler import Cycler','from cycler import cycler as print','from cycler import cycler as __annotations__',
    'print(make("color",'+repr(['r']*4097)+'))','print(make('+repr('x'*129)+',[]))',
    'print(make("color",['+repr('x'*129)+']))',
    'x="r"\nprint(make("color",[x]))','key="color"\nprint(make(key,["r"]))',
    'for row in make("color",["r"]):\n    row["color"]="g"',
    'for row in make("color",["r"]):\n    print(row[0])',
    'for row in make("color",["r"]):\n    key="color"\n    print(row[key])',
    'for row in make("color",["r"]):\n    print(row["color":])',
    'for row in make("color",["r"]):\n    print(row == row)',
    'for row in make("color",["r"]):\n    print(row.keys())',
    'for row in make("color",["r"]):\n    row.clear()',
    'for row in make("color",["r"]):\n    del row["color"]',
    'for row in make("color",["r"]):\n    for key in row:\n        print(key)',
    'for a,b in make("color",["r"]):\n    print(a,b)',
    'x=make("color",["r"])\nx.change_key("color","x")',
    'def f()->str:\n    return str(make("color",["r"]))\nprint(f())',
    'x=make("color",["r"])\nprint(make(x))',
    'make=1','C=1',
  ]
  for s in rejects:
   src.write_text(H+s+'\n')
   for mode in ('stdout','fresh','existing'):
    rs.unlink(missing_ok=True)
    if mode=='existing':rs.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rs])],d)
    assert r.returncode!=0 and r.stderr and not r.stdout,(s,r)
    assert (rs.read_bytes()==b'old\x00' if mode=='existing' else not rs.exists()),s
    assert not (d/'MUST_NOT_EXIST').exists()
    stats['atomic']+=1
  src.write_text('print(1)\n');a=run([sys.executable,conv,src],d)
  src.write_text(H+'print(1)\n');b=run([sys.executable,conv,src],d)
  assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_cycler' not in b.stdout;stats['unused']+=1
 print(json.dumps(stats), '90 randomized ordered single-key mappings; exact CPython stdout and error class/message on actual standalone Rust debug/optimized')
if __name__=='__main__':main()
