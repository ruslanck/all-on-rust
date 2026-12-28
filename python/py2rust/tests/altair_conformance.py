"""Pinned Altair bounded named inline point spec, native parity."""
import argparse,hashlib,os,random,subprocess,sys,tempfile,zipfile
from pathlib import Path
PINS=[('altair-6.4.0-py3-none-any.whl', '4a20a683b40e6c4ff4b23642552773bf453cb8229e21468853d906749e5e19f2'), ('attrs-26.1.0-py3-none-any.whl', 'c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309'), ('jinja2-3.1.6-py3-none-any.whl', '85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67'), ('jsonschema-4.26.0-py3-none-any.whl', 'd489f15263b8d200f8387e64b4c3a75f06629559fb73deb8fdfb525f2dab50ce'), ('jsonschema_specifications-2025.9.1-py3-none-any.whl', '98802fee3a11ee76ecaca44429fda8a41bff98b00a0f2838151b113f210cc6fe'), ('markupsafe-3.0.3-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl', 'd6dd0be5b5b189d31db7cda48b91d7e0a9795f31430b7f271219ab30f1d3ac9d'), ('referencing-0.37.0-py3-none-any.whl', '381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231'), ('rpds_py-2026.6.3-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl', 'ecabd69db66de867690f9797f2f8fa27ba501bbc24540cbdbdc649cd15888ba6'), ('typing_extensions-4.15.0-py3-none-any.whl', 'f0fa19c6845758ab08074a0cfa8b7aecb71c999ca73d62883bc25cc018c4e548'), ('narwhals-2.31.0-py3-none-any.whl', '0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6'), ('packaging-26.2-py3-none-any.whl', '5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e')]
ROOT=Path(__file__).resolve().parents[1]
HEADER='import altair as A\nimport altair\nfrom altair import Chart as C\n'
GOLDEN='import altair as A\nimport altair\nfrom altair import Chart as C\nspec=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\na=spec\nprint(len(a),a["mark"]["type"],a["$schema"])\nprint(a["config"]["view"]["continuousWidth"],a["config"]["view"]["continuousHeight"])\nprint(a["data"]["name"],len(a["data"]["values"]))\nprint(a["data"]["values"][0]["x"],spec["data"]["values"][-1]["y"])\nprint(A.Chart({\'name\':\'Empty\', \'values\':[]}).mark_point().to_dict()["data"]["name"])\nprint(len(altair.Chart({\'name\':\'source\', \'values\':[]}).mark_point().to_dict()["data"]["values"]))\n'
EXPECTED=b'4 point https://vega.github.io/schema/vega-lite/v6.4.1.json\n300 300\nsource 2\n1 -4\nEmpty\n0\n'
REJECTS=['print(C({"values":[{"x":1,"y":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C("https://example.com").mark_point().to_dict()["$schema"])\n', 'print(C(data={"name":"source","values":[]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"source","values":[]}).mark_bar().to_dict()["$schema"])\n', 'print(C({"name":"source","values":[]}).mark_point(size=5).to_dict()["$schema"])\n', 'print(C({"name":"source","values":[]}).mark_point().to_dict(validate=False)["$schema"])\n', 'print(C({"name":"source","values":[]}).mark_point().to_dict(format="vega")["$schema"])\n', 'print(C({"name":"source","values":[]}).mark_point().to_json())\n', 'print(C({"name":"a","name":"b","values":[]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a b","values":[]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"","values":[]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"é","values":[]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx","values":[]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":1}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":1,"y":2,"z":3}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":1,"x":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":True,"y":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":1.0,"y":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":1000001,"y":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":-1000001,"y":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C({"name":"a","values":[{"x":open("MUST_NOT_EXIST","w").write("x"),"y":2}]}).mark_point().to_dict()["$schema"])\n', 'print(C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}, {\'x\': 1, \'y\': 2}]}).mark_point().to_dict()["$schema"])\n', 'rows=[]\nprint(C({"name":"a","values":rows}).mark_point().to_dict()["$schema"])\n', "a=C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()\nprint(a)\n", "a=C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()\nprint(bool(a))\n", "a=C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()\nprint(a is a)\n", "a=C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()\nprint(a==a)\n", 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["datasets"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"]["values"][0])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"]["values"][0]["z"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"]["values"][True]["x"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"]["values"][64]["x"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"]["values"][-65]["x"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\ni=0\nprint(a["data"]["values"][i]["x"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a["data"]["values"][0:1]["x"])\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(len(a["data"]))\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\nprint(a.get("mark"))\n', 'a=C({\'name\':\'source\', \'values\':[{\'x\': 1, \'y\': 2}, {\'y\': -4, \'x\': 3}]}).mark_point().to_dict()\na["mark"]=1\n', "__builtins__=C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()\n", "__annotations__=C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()\n", 'from altair import Data\nprint(1)\n', 'import altair as len\nprint(1)\n', 'from altair import *\nprint(1)\n', "__builtins__=1\nprint(len(C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()))\n", "len=1\nprint(len(C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()))\n", "def f()->str:\n return C({'name':'source', 'values':[{'x': 1, 'y': 2}, {'y': -4, 'x': 3}]}).mark_point().to_dict()['$schema']\nprint(f())\n"]
VERSIONS=[("altair","6.4.0"),("attrs","26.1.0"),("jinja2","3.1.6"),("jsonschema","4.26.0"),("jsonschema-specifications","2025.9.1"),("MarkupSafe","3.0.3"),("referencing","0.37.0"),("rpds-py","2026.6.3"),("typing-extensions","4.15.0"),("narwhals","2.31.0"),("packaging","26.2")]
def verify(wheel,ref,pin):
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin
 with zipfile.ZipFile(wheel) as z:
  assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
  for n in z.namelist():
   if n.endswith("/"):continue
   p=ref/n;assert p.is_file() and not p.is_symlink() and p.read_bytes()==z.read(n),n
def chart(rows,name="source",alias="C",reverse=False):
 data={"name":name,"values":rows} if not reverse else {"values":rows,"name":name}
 return f"{alias}({data!r}).mark_point().to_dict()"
def documents():
 r=random.Random(257)
 docs=[]
 for n in range(65):
  rows=[]
  for i in range(n):
   x=r.choice((-1000000,0,1000000,r.randrange(-1000000,1000001)))
   y=r.choice((-1000000,0,1000000,r.randrange(-1000000,1000001)))
   rows.append({"x":x,"y":y} if i%2 else {"y":y,"x":x})
  docs.append((rows,("source","_","A_"+str(n),"x"*32)[n%4]))
 cases=[(GOLDEN,True)]
 for k in range(0,len(docs),4):
  code=HEADER
  for i,(rows,name) in enumerate(docs[k:k+4],k):
   c=chart(rows,name,("C","A.Chart","altair.Chart")[i%3],i%2)
   code+=f"a={c}\nb=a\nprint(len(a),b['mark']['type'],a['$schema'],b['data']['name'],len(b['data']['values']))\n"
   code+="print(b['config']['view']['continuousWidth'],a['config']['view']['continuousHeight'])\n"
   if rows:
    for idx in (0,-1,len(rows)-1,-len(rows)):
     code+=f"print(b['data']['values'][{idx}]['x'],a['data']['values'][{idx}]['y'])\n"
  cases.append((code,False))
 rows=docs[-1][0]
 for k in range(0,len(rows),16):
  code=HEADER+f"a={chart(rows)}\nb=a\na={chart([],'empty')}\n"
  for i in range(k,min(k+16,len(rows))):
   code+=f"print(b['data']['values'][{i}]['x'],b['data']['values'][{i-len(rows)}]['y'])\n"
  cases.append((code,False))
 cases.append((HEADER+"print(C({'values':[{'x':+1,'y':-0}], 'name':'a'}).mark_point().to_dict()['data']['values'][+0]['x'])\n",False))
 return docs,cases
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--wheel-dir",type=Path,required=True,action="append")
 p.add_argument("--altair-reference-dir",type=Path,required=True)
 p.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");p.add_argument("--rustc",default="rustc");a=p.parse_args()
 ref=a.altair_reference_dir.resolve()
 for wheel,pin in PINS:
  matches=[d.resolve()/wheel for d in a.wheel_dir if (d/wheel).is_file()];assert len(matches)==1,(wheel,matches);verify(matches[0],ref,pin)
 converter=a.converter.resolve();env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
 total=bins=atomics=inert=projections=0;digest=hashlib.sha256()
 docs,cases=documents()
 with tempfile.TemporaryDirectory(prefix="aor-altair-") as tmp:
  d=Path(tmp);src=d/"input.py";rust=d/"program.rs";exe=d/"native"
  refenv={"PYTHONPATH":str(ref),"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
  def run(argv,e=env):return subprocess.run([str(x) for x in argv],cwd=d,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
  def ok(q):assert q.returncode==0,(q.args,q.stdout[-800:],q.stderr[-1800:]);return q
  ok(run([sys.executable,"-S","-c","import altair,sys,importlib.metadata as md;assert sys.argv[1] in altair.__file__;assert sys.version_info[:3]==(3,12,16);assert all(md.version(n)==v for n,v in "+repr(VERSIONS)+")",ref],refenv))
  for code,golden in cases:
   src.write_text(code,encoding="utf-8")
   expected=ok(run([sys.executable,"-S",src],refenv)).stdout;ok(run([sys.executable,converter,src,"-o",rust]));data=rust.read_bytes();assert b"mod py_altair" in data;src.unlink()
   for level in ("0","3"):
    ok(run([a.rustc,"--edition=2021","-Awarnings","-C","opt-level="+level,rust,"-o",exe]));out=ok(run([exe],{"PATH":""}));assert not out.stderr and out.stdout==expected
    if golden:assert expected==EXPECTED
    digest.update(out.stdout);total+=len(out.stdout);bins+=1;projections+=len(out.stdout.splitlines())
  for rows,idx in [([],0),([],-1),([{"x":0,"y":1}],1),([{"x":0,"y":1}],-2)]:
   code=HEADER+"print("+chart(rows)+f"['data']['values'][{idx}]['x'])\n";src.write_text(code);q=run([sys.executable,"-S",src],refenv);assert q.returncode and not q.stdout and q.stderr.splitlines()[-1]==b"IndexError: list index out of range"
   ok(run([sys.executable,converter,src,"-o",rust]));ok(run([a.rustc,"--edition=2021","-Awarnings",rust,"-o",exe]));z=run([exe],{"PATH":""});assert z.returncode and not z.stdout and b"IndexError: list index out of range" in z.stderr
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
  for decl in ("import altair\n","import altair as A\n","from altair import Chart as C\n"):
   src.write_text(decl+"print(1)\n");got=ok(run([sys.executable,converter,src])).stdout;assert got==expected and b"mod py_altair" not in got;inert+=1
 print(f"PASS {len(docs)} bounded inline row-count cases, {len(cases)} source groups, {bins} actual debug+opt binaries/{projections} exact stdout lines, {total} stdout bytes SHA{digest.hexdigest()}, 4 exact reference bounds errors, {atomics} atomic rejects, {inert} inert")
if __name__=="__main__":main()
