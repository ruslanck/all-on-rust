"""Pinned outcome single-use value and error semantics, static synthetic workflows only."""
import argparse,hashlib,os,pathlib,random,re,stat,subprocess,sys,tempfile,zipfile
PINS={
"outcome-1.3.0.post0-py2.py3-none-any.whl":"e771c5ce06d1415e356078d3bdd68523f284b4ce5419828922b6871e65eda82b",
"attrs-26.1.0-py3-none-any.whl":"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309"}
SAMPLE='''from outcome import Value, Error, AlreadyUsedError
good = Value(7)
print(good.unwrap())
try:
    good.unwrap()
except AlreadyUsedError as reused:
    print("already used")
original = ValueError("demo")
bad = Error(original)
try:
    bad.unwrap()
except ValueError as caught:
    print(str(caught))
    print(caught is original)
try:
    bad.unwrap()
except AlreadyUsedError as again:
    print("already used")
'''
EXPECTED=b'7\nalready used\ndemo\nTrue\nalready used\n'
BASE='from outcome import Value as V, Error as E, AlreadyUsedError as A\nx=V(1)\nprint(x.unwrap())\n'
BAD=[
BASE+'x=V(2)\n',BASE+'y=x\n',BASE+'print(x.value)\n',BASE+'print(x)\n',
BASE+'x.send(None)\n',BASE+'x.asend(None)\n',BASE+'x.unwrap(1)\n',BASE+'x.unwrap(x=1)\n',
BASE+'print(x.unwrap(),x.unwrap())\n',BASE+'print(x.unwrap(),end="")\n',
BASE.replace('V(1)','V(1000001)'),BASE.replace('V(1)','V(-1000001)'),BASE.replace('V(1)','V(1.0)'),
BASE.replace('V(1)','V(1+2)'),BASE.replace('V(1)','V([1])'),BASE.replace('V(1)','V(x=1)'),
BASE.replace('V(1)','V()'),BASE.replace('V(1)','V("é")'),BASE.replace('V(1)','V("a\\n")'),
BASE.replace('V(1)','V('+repr('a'*129)+')'),BASE.replace('V(1)','V(open("MUST_NOT_EXIST","w"))'),
BASE.replace('V(1)','E("x")'),BASE.replace('V(1)','E(RuntimeError("x"))'),
BASE.replace('V(1)','E(ValueError())'),BASE.replace('V(1)','E(ValueError("ñ"))'),
BASE.replace('V(1)','E(ValueError("a","b"))'),BASE.replace('V(1)','E(ValueError(error="a"))'),
BASE.replace('V(1)','E(ValueError('+repr('a'*129)+'))'),BASE.replace('V(1)','E(ValueError(open("MUST_NOT_EXIST","w")))'),
BASE+'try:\n x.unwrap()\nexcept A:\n print("error")\n',BASE+'try:\n x.unwrap()\nexcept RuntimeError as err:\n print("error")\n',
BASE+'try:\n x.unwrap()\nexcept A as err:\n print(err)\n',BASE+'try:\n x.unwrap()\nexcept A as err:\n print(str(err)); print(open("MUST_NOT_EXIST","w"))\n',
BASE+'try:\n x.unwrap()\nexcept A as err:\n print("a")\nfinally:\n print("b")\n',
BASE+'try:\n x.unwrap()\nexcept A as err:\n print("a")\nelse:\n print("b")\n',
BASE+'try:\n x.unwrap()\nexcept A as err:\n print("a")\nexcept ValueError as errr:\n print("b")\n',
BASE+'try:\n x.unwrap()\n x.unwrap()\nexcept A as err:\n print("a")\n',
BASE+'try:\n x.unwrap()\nexcept A as x:\n print("a")\n',
BASE+'try:\n x.unwrap()\nexcept A as print:\n print("a")\n',
BASE+'try:\n x.unwrap()\nexcept A as err:\n print("a")\nprint(str(err))\n',
BASE+'ValueError=V(2)\n',BASE+'__builtins__=V(2)\n',
BASE+'a=V(2)\n'*17,
'from outcome import *\n','from outcome import capture\n','import outcome as print\n',
'from outcome import AlreadyUsedError\nAlreadyUsedError()\n',
'from outcome import Value\nv=Value(1)\n',
'from outcome import Value as V\nprint(V(3))\n',
'from outcome import Value as V\nimport math\nprint(V(3).unwrap())\n',
'from outcome import Value as V\ndef fn()->int:\n return 1\nprint(V(3).unwrap())\n',
'from outcome import Value as V\nprint(V(1).unwrap())\n'+'print(V(1).unwrap())\n'*16,
BASE+'x.unwrap()\n'*32,
]
def run(args,cwd,env=None):
 return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=180)
def sha(b):return hashlib.sha256(b).hexdigest()
def compare_ref(root,ref,src):
 p=root/'case.py';p.write_text(src)
 return run([sys.executable,'-I','-c','import sys,runpy;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name="__main__")',ref,p],root)
def fixtures():
 yield SAMPLE
 rng=random.Random(289)
 literals=[None,True,False,-1000000,1000000,0,"",'a"b',"'\\", 'a'*128, '[]{}<>']
 literals.extend(rng.randrange(-1000000,1000001) for _ in range(160))
 for i in range(0,len(literals),16):
  block=literals[i:i+16]
  out='import outcome as O\n'
  for j,x in enumerate(block):
   if j%2==0:
    out+=f'v{j}=O.Value({x!r})\nprint(v{j}.unwrap())\ntry:\n v{j}.unwrap()\nexcept O.AlreadyUsedError as e{j}:\n print(str(e{j}))\n'
   else:out+=f'print(O.Value({x!r}).unwrap())\n'
  yield out
 for j in range(8):
  out='from outcome import Error as E, AlreadyUsedError as A\n'
  for i in range(8):
   msg=rng.choice(["",'"quote"',"slash\\","x"*128,"a'b","demo"])
   out+=f'original{i}=ValueError({msg!r})\nother{i}=ValueError({msg!r})\nbad{i}=E(original{i})\n'
   out+=f'try:\n bad{i}.unwrap()\nexcept ValueError as e{i}:\n print(str(e{i}))\n print(e{i} is original{i})\n print(e{i} is other{i})\ntry:\n bad{i}.unwrap()\nexcept A as used{i}:\n print("second")\n print(str(used{i}))\n'
  yield out
 yield 'from outcome import Error as E\ntry:\n E(ValueError("demo")).unwrap()\nexcept ValueError as e:\n print(str(e))\n'
 yield 'import outcome as O\nprint(O.Value(8).unwrap())\nO.Error(ValueError("test error")).unwrap()\n'
 yield 'from outcome import Error as E\nE(ValueError("")).unwrap()\n'
 yield BASE+'x.unwrap()\n'
 yield 'from outcome import Value as V, AlreadyUsedError as A\ntry:\n print(V(8).unwrap())\nexcept A as e:\n print("not reached")\n'
 yield 'from outcome import Error as E, AlreadyUsedError as A\ntry:\n E(ValueError("wrong")).unwrap()\nexcept A as e:\n print("not reached")\n'
DIRECT='mod py_rt { pub type Pos=(usize,usize); pub fn fail(_p:Pos,m:&str)->! {eprintln!("{}",m);std::process::exit(1)} }\nmod py_outcome {\n    include!("NATIVE");\n}\nuse py_outcome::*;\nfn main(){\n let p=(1,1);\n let args:Vec<_>=std::env::args().collect();\n if args.len()>1 {\n    match args[1].as_str() {\n      "int"=>{let _=Value::int(1000001,p);},\n      "text"=>{let _=Value::text(&"x".repeat(129),p);},\n      "exception"=>{let _=exception("é",p);},\n      _=>unreachable!()\n    }\n    return;\n }\n for i in -512_i128..=512 {\n    let v=Value::int(i,p);let mut o=Outcome::value(v);\n    match o.unwrap(){Ok(v)=>println!("{}",v.display()),Err(_)=>panic!()}\n    let e=match o.unwrap(){Err(e)=>e,Ok(_)=>panic!()};\n    assert!(e.kind()==Kind::AlreadyUsedError && e.message()=="");\n    let e2=match o.unwrap(){Err(e)=>e,Ok(_)=>panic!()};\n    assert!(!is_same(&e,&e2));\n    let msg=i.to_string();let err=exception(&msg,p);let other=exception(&msg,p);\n    let mut a=Outcome::error(err.clone());let mut b=Outcome::error(err.clone());\n    let first=match a.unwrap(){Err(e)=>e,Ok(_)=>panic!()};\n    let second=match b.unwrap(){Err(e)=>e,Ok(_)=>panic!()};\n    assert!(is_same(&first,&err)&&is_same(&first,&second)&&!is_same(&first,&other));\n    assert!(first.kind()==Kind::ValueError&&first.message()==msg);\n    let failed=match a.unwrap(){Err(e)=>e,Ok(_)=>panic!()};\n    assert!(failed.kind()==Kind::AlreadyUsedError&&failed.message()==""&&!is_same(&failed,&err));\n }\n}\n'
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--wheel-dir',required=True,type=pathlib.Path);parser.add_argument('--rustc',required=True,type=pathlib.Path);args=parser.parse_args()
 converter=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=args.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-outcome-') as name:
  d=pathlib.Path(name);ref=d/'reference';ref.mkdir();members=0
  for fname,digest in PINS.items():
   f=args.wheel_dir/fname;assert sha(f.read_bytes())==digest
   with zipfile.ZipFile(f) as z:
    for m in z.infolist():
     assert not pathlib.PurePosixPath(m.filename).is_absolute() and '..' not in pathlib.PurePosixPath(m.filename).parts
     if m.is_dir():continue
     assert not stat.S_ISLNK(m.external_attr>>16)
     target=ref/m.filename;assert not target.exists();target.parent.mkdir(parents=True,exist_ok=True)
     payload=z.read(m);target.write_bytes(payload);assert target.read_bytes()==payload;members+=1
  assert members==47
  output=b'';count=0;failures=0;execenv={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  for src in fixtures():
   count+=1;ref_result=compare_ref(d,ref,src)
   assert ref_result.returncode in (0,1),(src,ref_result.stderr)
   if ref_result.returncode:
    failures+=1
    cls=ref_result.stderr.rstrip().splitlines()[-1]
    assert cls.startswith(b'ValueError') or cls==b'outcome.AlreadyUsedError',cls
   else:assert ref_result.stderr==b''
   output+=ref_result.stdout
   p=d/'case.py';rs=d/'case.rs';bin=d/'case'
   code=run([sys.executable,'-I',converter,p,'-o',rs],d);assert code.returncode==0,(src,code.stderr)
   assert b'mod py_outcome' in rs.read_bytes()
   for flags in ([],['-O']):
    comp=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',bin],d);assert comp.returncode==0,comp.stderr
    actual=run([bin],d,execenv)
    assert actual.returncode==ref_result.returncode and actual.stdout==ref_result.stdout,(src,actual,ref_result)
    if ref_result.returncode:assert actual.stderr.rstrip().endswith(b': runtime error: '+cls),(src,actual.stderr,cls)
    else:assert actual.stderr==b''
  for src in BAD:
   p=d/'bad.py';p.write_text(src);rs=d/'bad.rs'
   for mode in ('stdout','fresh','old'):
    if rs.exists():rs.unlink()
    if mode=='old':rs.write_bytes(b'// keep\n')
    cmd=[sys.executable,'-I',converter,p]+([] if mode=='stdout' else ['-o',rs])
    actual=run(cmd,d);assert actual.returncode!=0 and actual.stdout==b'' and not (d/'MUST_NOT_EXIST').exists(),(src,mode,actual)
    if mode=='old':assert rs.read_bytes()==b'// keep\n'
    else:assert not rs.exists()
  # Direct native ownership and error identity check in both build modes.
  import json
  native=converter.parent/'native/outcome.rs';direct=d/'direct.rs'
  direct.write_text(DIRECT.replace('"NATIVE"',json.dumps(str(native))))
  expected_direct="".join(f"{i}\n" for i in range(-512,513)).encode()
  guards={"int":b"ValueError: outcome int outside supported bounds\n","text":b"ValueError: outcome text outside supported ASCII bounds\n","exception":b"ValueError: outcome exception message outside supported ASCII bounds\n"}
  for flags in ([],["-O"]):
   comp=run([rustc,"--edition=2021","-Awarnings",*flags,direct,"-o",bin],d);assert comp.returncode==0,comp.stderr
   actual=run([bin],d,execenv);assert actual.returncode==0 and actual.stderr==b"" and actual.stdout==expected_direct,actual
   for mode,expected in guards.items():
    actual=run([bin,mode],d,execenv);assert actual.returncode==1 and actual.stderr==expected and actual.stdout==b"",actual
  print(f"Native ownership checks: 1025 per mode, 3 bounds per mode, SHA256 {sha(expected_direct)}")
  print(f"{count} source workflows, {count*2} actual debug/opt binaries, {failures} uncaught exception workflows, {len(output.splitlines())} stdout projections, {len(output)} bytes, SHA256 {sha(output)}, {len(BAD)*3} atomics, {members} pinned members")
if __name__=='__main__':main()
