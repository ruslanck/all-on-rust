"""Pinned fastjsonschema 2.22.3 differential checks for the fixed-schema subset.

Only bounded trusted synthetic literal schemas and instances reach the reference.
"""
import argparse
import hashlib
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
PIN="f670b443830b75aca3f00b75949efa20f4b2a80302ec7a21505c28dd54cffd43"
MIN,MAX=-(1<<127),(1<<127)-1
HEADER="import fastjsonschema as f\nfrom fastjsonschema import compile as c\n"
TYPES=["null","boolean","integer","number","string","array","object"]
VALUES=[None,True,False,MIN,MAX,-1,0,1,1.0,-0.0,1.25,-2.5,"","\x00\n\té😀","Я\u2028\u2029","x"*4096,[],[1,True,None,"x",2.0],{},{"α":True,"":None," 😀":"a","\x00":1}]
KEYS=["a","z","é","😀","\x00","\n","'","\"","\\","a b","", "\u0378","\u2028","\ud7ff","\ue000","\U0010ffff"]
def expr(schema,data,mode=None,key=None):
    main=f"c({schema!r})({data!r})"
    if mode=='len': return f"len({main})"
    if mode=='bool': return f"bool({main})"
    if mode=='key': return f"{main}[{key!r}]"
    return main
def projections(value):
    if type(value) is list:
        return [('len',None),('bool',None)]+[('key',k) for k in range(-len(value),len(value))]
    if type(value) is dict:
        return [('len',None),('bool',None)]+[('key',k) for k in value]
    return [(None,None)]
def expected_valid(schema,data):
    if 'type' in schema:
        kind=schema['type']
        match=type(data)
        ok={
            'null':data is None,'boolean':match is bool,'integer':match is int or (match is float and data.is_integer()),
            'number':match in (int,float),'string':match is str,'array':match is list,'object':match is dict,
        }[kind]
        if not ok:return False
    return type(data) is not dict or all(k in data for k in schema.get('required',[]))
def cases():
    valid=[]; invalid=[]
    for schema in [{},{'required':[]},{'required':['a']},*({'type':t} for t in TYPES)]:
        for data in VALUES:
            (valid if expected_valid(schema,data) else invalid).append((schema,data))
    # Explicit required error precedence and sorted repr edge cases.
    for schema in [{'required':KEYS[::-1]},{'required':KEYS[::-1],'type':'object'},{'required':['z','a'],'type':'array'},{'type':'object','required':['a','z']}]:
        for data in ({},{'z':None},{k:1 for k in KEYS},[],42):
            (valid if expected_valid(schema,data) else invalid).append((schema,data))
    keys=[f'k{i}' for i in range(64)]
    valid += [({'type':'object','required':keys},{k:i for i,k in enumerate(keys)}),({'type':'array'},list(range(64)))]
    rng=random.Random(883351)
    for i in range(96):
        keys=rng.sample(KEYS,rng.randrange(0,len(KEYS)+1))
        data={k:rng.choice(VALUES[:15]) for k in keys}
        req=list(keys)
        rng.shuffle(req)
        schema={'type':'object','required':req}
        valid.append((schema,data))
        if keys:
            (invalid if i%4==0 else valid).append((schema, {k:v for k,v in data.items() if k!=keys[0]} if i%4==0 else dict(data)))
    # Ensure full diagnostic coverage with sampled invalid values while avoiding
    # a compiled executable per repeated matrix element.
    sample=[]
    for kind in TYPES:
        sample+= [pair for pair in invalid if pair[0].get('type')==kind][:5]
    sample+= [pair for pair in invalid if 'required' in pair[0] and type(pair[1]) is dict][:30]
    sample+= [({'type':'integer'},1.0000000000000002),({'type':'integer'},5e-324),({'type':'integer'},-5e-324)]
    return valid,sample
def valid_program(cases):
    code=[HEADER]
    for schema,data in cases:
        for mode,key in projections(data):
            code.append(f"print({expr(schema,data,mode,key)})")
    return '\n'.join(code)+'\n'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args()
    wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN,"wrong reference wheel"
    converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r): assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    valid,invalid=cases();total=runs=rejects=errors=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-fastjsonschema-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        refenv=env|{"PYTHONPATH":str(wheel)}
        probe=run([sys.executable,'-S','-c',"import fastjsonschema,sys; print(fastjsonschema.VERSION); assert sys.argv[1] in fastjsonschema.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b'2.22.3\n'
        for i in range(0,len(valid),12):
            src.write_text(valid_program(valid[i:i+12]),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_fastjsonschema' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for schema,data in invalid:
            source=expr(schema,data,'len' if type(data) in (dict,list) else None)
            refscript=HEADER+f"try:\n    {source}\nexcept f.JsonSchemaValueException as e:\n    print(str(e))\nelse:\n    raise AssertionError('reference unexpectedly accepted')\n"
            src.write_text(refscript,encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            src.write_text(HEADER+'print("before")\n'+f"print({source})\n"+'print("after")\n',encoding='utf-8')
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode==1 and got.stdout==b'before\n' and got.stderr.endswith(b'runtime error: JsonSchemaValueException: '+want.stdout),(schema,data,got.stdout,got.stderr,want.stdout)
                errors+=1
                sha.update(want.stdout)
        operations=[
            'c({})', 'c({},1)(1)', 'c({},use_default=False)(1)','c({})()','c({})(1,2)','c({})(data=1)',
            'c({"$ref":"https://example.test/schema"})(1)','c({"type":["integer","number"]})(1)','c({"type":"unknown"})(1)','c({"type":"number","type":"integer"})(1)','c({"properties":{}})(1)','c({"required":"a"})(1)','c({"required":["a","a"]})(1)','c({"required":[1]})(1)',
            'c({})({})','c({})([])','x=c({})','c({})([[]])','len(c({})({1:2}))','len(c({})({"a":1,"a":2}))','len(c({})({"a":[]}))',
            'c({})(1e999)','c({})(170141183460469231731687303715884105728)','c({})(-170141183460469231731687303715884105729)','c({})(b"a")','c({})(1j)','x=1\nc({})(x)','s={}\nc(s)(1)','c({})(())',
            'c({})({"a":1})["b"]','c({})([1])[1]','c({})([1])[True]','c({})([1])[-2]','c({})([1])[:]',
            'k="a"\nc({})({"a":1})[k]', 'k=0\nc({})([1])[k]', 'len=1\nprint(len(c({})([])))','bool=1\nprint(bool(c({})({})))','__annotations__=False\nx:int=1',
            'from fastjsonschema import *','from fastjsonschema import compile','from fastjsonschema import compile as __builtins__','import fastjsonschema as print','f.compile_to_code({})','f.validate({},1)','c=2','f=2',
            'c({})('+repr('a'*4097)+')',
            'len(c({})('+repr(list(range(65)))+'))',
            'len(c({})('+repr({str(i):0 for i in range(65)})+'))',
            'len(c({})('+repr({'a'*257:1})+'))',
            'len(c('+repr({'required':['a'*257]})+')({}))',
            'len(c('+repr({'required':[f'k{i}' for i in range(65)]})+')({}))',
            'len(c('+repr({'required':['a'*255+chr(i+33) for i in range(17)]})+')({}))',
            'len(c({})('+repr({'a':'x'*4096})+'))',
            'len(c({})(["\\ud800"]))',
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt,arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in ('import fastjsonschema\n','import fastjsonschema as F\n','from fastjsonschema import compile as C\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_fastjsonschema' not in b.stdout
    print(f'PASS fastjsonschema: {len(valid)} valid literal cases, {runs} actual successful binaries, {total} exact stdout bytes, {len(invalid)} invalid cases/{errors} actual failing binaries with exact reference messages, combined SHA {sha.hexdigest()}, {rejects} atomic rejects, 3 inert imports')

if __name__=='__main__':main()
