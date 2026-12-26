"""Pinned Draft 2020-12 local type and required checks vs compiled Rust."""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import random
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'jsonschema-4.26.0-py3-none-any.whl': 'd489f15263b8d200f8387e64b4c3a75f06629559fb73deb8fdfb525f2dab50ce',
    'attrs-26.1.0-py3-none-any.whl': 'c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309',
    'jsonschema_specifications-2025.9.1-py3-none-any.whl': '98802fee3a11ee76ecaca44429fda8a41bff98b00a0f2838151b113f210cc6fe',
    'referencing-0.37.0-py3-none-any.whl': '381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231',
    'rpds_py-2026.9.1-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl': 'addeda51556dac7c1a2f14cda62db8b621cd12afba3091d03a96c72932387eab',
    'typing_extensions-4.16.0-py3-none-any.whl': '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8',
}
VERSIONS = {
    'jsonschema': '4.26.0', 'attrs': '26.1.0', 'jsonschema-specifications': '2025.9.1',
    'referencing': '0.37.0', 'rpds-py': '2026.9.1', 'typing-extensions': '4.16.0',
}
HEADER = "import jsonschema as js\nfrom jsonschema import Draft202012Validator as V\n"
TYPES = ('null','boolean','integer','number','string','array','object')
ALPHABET = ''.join(chr(i) for i in range(256)) + 'Яёé😃\U0010ffff\u2028\u2029\ufeff'
MIN, MAX = -(1<<127), (1<<127)-1

def documents():
    keys = ('', 'x', 'y', 'a\x00b', '🦀', 'ключ', 'é', 'e\u0301', '\u2028', '\U0010ffff')
    values = [None,True,False,MIN,MAX,-1,0,1,-0.0,0.0,1.0,-1.0,1.5,-1.5,
              5e-324,-5e-324,1.7976931348623157e308,2.2250738585072014e-308,
              4503599627370495.5,4503599627370496.0,"",ALPHABET,'é'*2048,[],
              {},[1,True,"x",None,0.5],list(range(64)),
              {k:i for i,k in enumerate(keys)},
              {str(i):i for i in range(64)}, {'é'*128: 'é'*1920}]
    rng = random.Random(160526)
    for i in range(150):
        number = struct.unpack('>d', rng.randbytes(8))[0]
        if math.isfinite(number):
            values.append(number)
    for value in values:
        for t in (None, *TYPES):
            for req in (None, [], ['x'], ['🦀','a\x00b']):
                schema = {}
                if t is not None: schema['type'] = t
                if req is not None: schema['required'] = req
                yield schema, value
    for i in range(320):
        keys = [''.join(chr(c) for c in rng.sample(range(0x20,0xd800), k=rng.randrange(1,8))) for _ in range(rng.randrange(0,12))]
        keys = list(dict.fromkeys(keys))
        value = {k: rng.choice([None,True,False,-12,16,3.25,'str']) for k in keys}
        req = rng.sample(keys,k=rng.randrange(len(keys)+1))
        if i%2==0: req.append('missing')
        yield {'required':req,'type':'object'},value

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reference', type=Path, required=True, help='Directory containing the six exact reference wheels')
    ap.add_argument('--rustc',default='rustc')
    ap.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=ap.parse_args();converter=args.converter.resolve();rustc=shutil.which(args.rustc);assert rustc
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r): assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(documents());total=0;runs=0;rejects=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-jsonschema-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        # Verify exact trusted wheels before extracting; never install or run arbitrary input.
        for filename,pin in PINS.items():
            wheel=args.reference.resolve()/filename
            assert hashlib.sha256(wheel.read_bytes()).hexdigest()==pin,filename
            with zipfile.ZipFile(wheel) as z:
                for info in z.infolist():
                    name=Path(info.filename)
                    assert not name.is_absolute() and '..' not in name.parts and not stat.S_ISLNK(info.external_attr>>16)
                    assert info.file_size < 32*1024*1024
                    target=ref/name
                    if info.is_dir():target.mkdir(parents=True,exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(info))
        refenv=env|{"PYTHONPATH":str(ref)}
        probe=run([sys.executable,'-S','-c',"import jsonschema,attrs,referencing,rpds,jsonschema_specifications,typing_extensions,importlib.metadata,sys,json; assert all(sys.argv[1] in m.__file__ for m in (jsonschema,attrs,referencing,rpds,jsonschema_specifications,typing_extensions)); print(json.dumps({k:importlib.metadata.version(k) for k in json.loads(sys.argv[2])}))",ref,json.dumps(VERSIONS)],folder,refenv);require(probe)
        assert json.loads(probe.stdout)==VERSIONS
        for i in range(0,len(docs),256):
            statements=[f"print({'V' if (j+i)%2 else 'js.Draft202012Validator'}({schema!r}).is_valid({value!r}))"
                        for j,(schema,value) in enumerate(docs[i:i+256])]
            src.write_text(HEADER+'\n'.join(statements)+'\n',encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_jsonschema' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        operations=[
            'V({})','V({}).is_valid()','V({}).is_valid(1,2)','V({}).is_valid(instance=1)',
            'V(schema={}).is_valid(1)','V({},registry=None).is_valid(1)',
            'V({"$ref":"https://example.invalid/a"}).is_valid(1)',
            'V({"$dynamicRef":"https://example.invalid/a"}).is_valid(1)',
            'V({"$schema":"https://example.invalid/a"}).is_valid(1)',
            'V({"properties":{"a":{}}}).is_valid({})',
            'V({"additionalProperties":False}).is_valid({})',
            'V({"type":["integer","number"]}).is_valid(1)',
            'V({"type":"invalid"}).is_valid(1)', 'V({"type":None}).is_valid(1)',
            'V({"type":"integer","type":"number"}).is_valid(1)',
            'V({"required":"a"}).is_valid({})','V({"required":["a","a"]}).is_valid({})',
            'V({"required":( "a", )}).is_valid({})',
            'V({"required":[1]}).is_valid({})','V({"required":["\\ud800"]}).is_valid({})',
            'V({"required":'+repr(['a'+str(i) for i in range(65)])+'}).is_valid({})',
            'V({"required":'+repr(['é'*129])+'}).is_valid({})',
            'V({"required":'+repr([str(i).zfill(3)+'x'*252 for i in range(17)])+'}).is_valid({})',
            'V({**{}}).is_valid(1)','V(True).is_valid(1)','V([]).is_valid(1)',
            's={}\nV(s).is_valid(1)','V({}).is_valid(1+2)','V({}).is_valid(1j)',
            'V({}).is_valid(b"abc")','V({}).is_valid((1,2))','V({}).is_valid({1,2})',
            'V({}).is_valid([[1]])','V({}).is_valid({"x":{}})',
            'V({}).is_valid({1:2})','V({}).is_valid({"a":1,"a":2})',
            'V({}).is_valid({**{}})','V({}).is_valid([*[1]])',
            'V({}).is_valid('+repr(list(range(65)))+')',
            'V({}).is_valid('+repr({str(i):0 for i in range(65)})+')',
            'V({}).is_valid('+str(MIN-1)+')','V({}).is_valid('+str(MAX+1)+')',
            'V({}).is_valid(1e309)','V({}).is_valid(-1e309)',
            'V({}).is_valid("\\ud800")','V({}).is_valid({"\\udfff":0})',
            'V({}).is_valid('+repr('a'*4097)+')',
            'V({}).is_valid('+repr({'é'*129:0})+')',
            'V({}).is_valid('+repr(['é'*1025,'é'*1024])+')',
            'V({}).is_valid('+repr({'a':'a'*4096})+')',
            'x=1\nV({}).is_valid(x)','V({}).validate(1)',
            'js.validate(1,{})','V({}).is_valid(open("MUST_NOT_EXIST","w"))',
            'from jsonschema import *','from jsonschema import Draft7Validator',
            'import jsonschema as print','from jsonschema import Draft202012Validator as __builtins__',
            'V=2','js=2',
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
        for header in ('import jsonschema\n','import jsonschema as J\n','from jsonschema import Draft202012Validator\n','from jsonschema import Draft202012Validator as V\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_jsonschema' not in b.stdout
    print(f'PASS jsonschema: {len(docs)} reference documents, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, 4 inert imports')

if __name__=='__main__':main()
