#!/usr/bin/env python3
"""Compare bounded scalar adapter with the pinned official PyYAML wheel, synthetic fixtures only."""
import argparse
import hashlib
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import zipfile

PIN = "16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426"
MIN, MAX = -(1 << 127), (1 << 127)-1
def run(args, cwd, env=None):
    return subprocess.run([str(s) for s in args], cwd=cwd, env=env, capture_output=True, timeout=90)
def require(cond, result):
    if not cond:
        raise AssertionError((result.args, result.returncode, result.stdout[-2000:], result.stderr[-2000:]))
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--converter", type=Path, default=Path(__file__).resolve().parents[1]/"py2rust.py")
    parser.add_argument("--rustc", default="rustc")
    args = parser.parse_args()
    wheel = args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == PIN
    converter = args.converter.resolve()
    prefix = "import yaml as Y\nfrom yaml import safe_load as L, safe_dump as D\n"
    rng = random.Random(146)
    values = [MIN, MIN+1, -999, -42, -1, 0, 1, 42, MAX-1, MAX] + [rng.randrange(MIN, MAX+1) for _ in range(500)]
    words=[v for w in ("true", "false", "yes", "no", "on", "off") for v in (w,w.capitalize(),w.upper())]
    fixtures=[]
    for suffix in ("", "\n","\n...\n"):
        inputs=[str(v)+suffix for v in values]+[v+suffix for v in words]
        for offset in range(0,len(inputs),80):
            fixtures.append(prefix+"".join("print(L("+repr(v)+"))\nprint(D(Y.safe_load("+repr(v)+")))\n" for v in inputs[offset:offset+80]))
    fixtures.append(prefix+"""def marker(x: int)->int:
    print('once')
    return x
def bool_marker(x: bool)->bool:
    print('bool once')
    return x
v=L('1')
b=Y.safe_load('YES')
print(D(marker(v+3)))
print(Y.safe_dump(bool_marker(b)))
print(D(False))
print(D(0))
""")
    # These are compile-time rejections; never send these fixtures to PyYAML.
    unsupported = [
        "L()", "L(1)", "L(*['1'])", "L(stream='1')", "L('1',2)",
        "x='1'\nprint(L(x))", "L('1'+'2')", "L('0x42')", "L('012')", "L('+1')", "L('-0')",
        "L('null')", "L('False ')","L('TrUe')","L('1.0')","L('1e3')","L('1_000')",
        "L('1\\n\\n')", "L('1\\r\\n')", "L('1\\n...\\n2')","L('---\\n1')",
        "L('[1]')","L('key: 1')","L('1 # comment')","L('!!int 1')","L('&a 1')","L('*a')",
        "L('!!python/object/apply:os.system [MUST_NOT_EXIST]')",
        f"L({str(MAX+1)!r})",f"L({str(MIN-1)!r})","L('"+'9'*46+"')",
        "L('１')", "L('\\ud800')","D()", "D(1,2)", "D(1,stream=None)", "D(data=1)",
        "D(1.0)","D(None)","D('x')","D([1])","D({'x': 1})",
        "D(open('MUST_NOT_EXIST','w'))","Y.load('1')",
        "from yaml import FullLoader","from yaml import *", "from yaml import safe_load as print",
        "from yaml import safe_dump as __builtins__","print(L)", "L=1",
    ]
    outputs=0;compiled=0;rejected=0
    with tempfile.TemporaryDirectory(prefix="yaml-conformance-") as tmp:
        root=Path(tmp); ref=root/"reference"; ref.mkdir()
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(ref)
        clean=os.environ.copy(); clean.pop("PYTHONPATH",None)
        reference=clean|{"PYTHONPATH":str(ref),"PYTHONNOUSERSITE":"1"}
        native=clean|{"PATH":""}
        for index,source in enumerate(fixtures):
            folder=root/f"ok{index}";folder.mkdir(); path=folder/"input.py";path.write_text(source)
            expected=run([sys.executable,path],folder,reference);require(expected.returncode==0 and not expected.stderr,expected)
            rust=folder/"input.rs";tr=run([sys.executable,converter,path,"-o",rust],folder,clean)
            require(tr.returncode==0 and b"mod py_yaml_scalar" in rust.read_bytes(),tr)
            path.unlink()
            for opt in ([],["-O"]):
                binpath=folder/"run";build=run([args.rustc,"--edition=2021",*opt,rust,"-o",binpath],folder,clean);require(build.returncode==0,build)
                got=run([binpath],folder,native);require(got.returncode==0 and got.stdout==expected.stdout and not got.stderr,got)
                outputs+=len(got.stdout);compiled+=1
        for index,stmt in enumerate(unsupported):
            folder=root/f"bad{index}";folder.mkdir();path=folder/"input.py";path.write_text(prefix+stmt+"\n")
            output=folder/"output.rs"
            for mode in ("stdout","new","existing"):
                if mode=="existing":output.write_bytes(b"old")
                got=run([sys.executable,converter,path,*([] if mode=="stdout" else ["-o",output])],folder,clean)
                require(got.returncode!=0 and not got.stdout and b"input.py:" in got.stderr and b"Traceback " not in got.stderr,got)
                assert (output.read_bytes()==b"old" if mode=="existing" else not output.exists())
                assert not (folder/"MUST_NOT_EXIST").exists()
                rejected+=1
        for i,source in enumerate(("import yaml\n","from yaml import safe_load as L\nprint(7)\n","from yaml import safe_dump as D\nprint(7)\n")):
            path=root/f"unused{i}.py";path.write_text(source);got=run([sys.executable,converter,path],root,clean)
            require(got.returncode==0 and b"mod py_yaml_scalar" not in got.stdout,got)
    print(f"PASS yaml: {compiled} actual reference binaries, {outputs} exact stdout bytes, {rejected} atomic rejects, 3 inert imports; 500 random ints and all 18 boolean spellings with 3 admitted suffixes")
if __name__=="__main__":
    main()
