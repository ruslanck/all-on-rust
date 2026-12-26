"""Pinned cbor2 6.3.0 vs actual compiled Rust for definite shortest CBOR primitives."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

PIN="4f160b662059cc30ced4436fca332f4c27d0259698a5bde8373c9c6f829aabdf"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import cbor2 as c\nfrom cbor2 import dumps as d, loads as l\n"
MIN,MAX=-(1<<64),(1<<64)-1
ALPHABET=''.join(chr(c) for c in range(256))+'Яёé😃🌌\U0010ffff\u2028\u2029\ufeff'

def values():
    items=[None,True,False,0,MIN,MAX,"",b"",ALPHABET,bytes(range(256))]
    for n in (0,1,22,23,24,25,254,255,256,257,65534,65535,65536,65537,2**32-1,2**32,2**32+1,MAX):
        items.extend((n,-1-n))
    for n in (0,1,22,23,24,25,254,255,256,257,4095,4096):
        items.extend((b'a'*n,'x'*n))
    for n in (11,12,13,127,128,129,2047,2048):
        items.append('é'*n)
    for n in (5,6,7,63,64,65,1024):
        items.append('😃'*n)
    rng=random.Random(4379)
    for i in range(260):
        mode=i%4
        if mode==0: items.append(rng.randrange(MIN,MAX+1))
        elif mode==1: items.append(rng.randbytes(rng.randrange(0,320)))
        elif mode==2: items.append(''.join(rng.choices(ALPHABET,k=rng.randrange(0,120))))
        else:
            codes=[rng.randrange(0x110000) for _ in range(rng.randrange(0,80))]
            items.append(''.join(chr(c) for c in codes if not 0xd800<=c<=0xdfff))
    return items

def scenario(items, encoded):
    code=[HEADER,
          "def echo_i(v: int) -> int:\n    return v",
          "def echo_b(v: bytes) -> bytes:\n    return v",
          "def echo_s(v: str) -> str:\n    return v",
          "def echo_f(v: bool) -> bool:\n    return v",
          "def nothing() -> None:\n    print('None effect')",
          "def once(v: int) -> int:\n    print('once')\n    return v",
          "print(d(once(24), canonical=True))", "print(d(nothing(),canonical=False))"]
    methods={int:"echo_i", bytes:"echo_b", str:"echo_s", bool:"echo_f"}
    for i,(v,raw) in enumerate(zip(items,encoded)):
        method=methods.get(type(v))
        expression=repr(v) if method is None else f"{method}({v!r})"
        code.extend((f"print(d({expression}))",
                     f"print(c.dumps({expression},canonical=True))",
                     f"print(c.dumps({v!r},canonical=False))",
                     f"print(l({raw!r}))",
                     f"print(c.loads({raw!r}))"))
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
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=values();total=0;runs=0;rejects=0;caps=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='aor-cbor2-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'reference';ref.mkdir()
        # Copy only the pinned reference package init, native extension and
        # version metadata, no arbitrary archive paths or installation.
        names=("cbor2/__init__.py","cbor2/_cbor2.cpython-312-x86_64-linux-gnu.so","cbor2-6.3.0.dist-info/METADATA")
        with zipfile.ZipFile(wheel) as z:
            for name in names:
                info=z.getinfo(name)
                assert not stat.S_ISLNK(info.external_attr>>16) and info.file_size < 10*1024*1024
                target=ref/name;target.parent.mkdir(exist_ok=True)
                target.write_bytes(z.read(name))
        refenv=env|{"PYTHONPATH":str(ref)}
        probe=run([sys.executable,'-S','-c',"import cbor2,importlib.metadata,sys; print(importlib.metadata.version('cbor2')); assert sys.argv[1] in cbor2.__file__",ref],folder,refenv);require(probe);assert probe.stdout==b'6.3.0\n'
        src.write_text("import cbor2,json\nvalues="+repr(docs)+"\nout=[]\nfor v in values:\n a=cbor2.dumps(v)\n assert a==cbor2.dumps(v,canonical=True)==cbor2.dumps(v,canonical=False)\n b=cbor2.loads(a)\n assert type(b) is type(v) and b==v\n out.append(a.hex())\nprint(json.dumps(out))\n",encoding='utf-8')
        oracle=run([sys.executable,'-S',src],folder,refenv);require(oracle)
        encoded=[bytes.fromhex(x) for x in json.loads(oracle.stdout)]
        assert len(encoded)==len(docs)
        for i in range(0,len(docs),12):
            src.write_text(scenario(docs[i:i+12],encoded[i:i+12]),encoding='utf-8')
            want=run([sys.executable,'-S',src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            assert b'mod py_cbor2' in rust.read_bytes() and b'mod py_bytes' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        outside = (
            b'', b'\x18', b'\x19\x01', b'\x1a\x00\x01', b'\x1b\x01',
            b'\x18\x17', b'\x19\x00\xff', b'\x1a\x00\x00\xff\xff',
            b'\x1b\x00\x00\x00\x00\xff\xff\xff\xff', b'\x38\x01',
            b'\x00\x01', b'\xf4\x00', b'\xf6\xf6', b'\xf7',
            b'\xf8\x14', b'\xf9\x3c\x00', b'\xfa\x00\x00\x00\x00', b'\xfb'+b'\x00'*8,
            b'\x1c',b'\x1d',b'\x1e',b'\x1f',b'\x5f\xff',b'\x7f\xff',b'\x9f\xff',
            b'\x80', b'\xa0', b'\xc0\x00', b'\xc2\x41\x01', b'\xc3\x41\x01',
            b'\x42\x00', b'\x41\x00\x01', b'\x58\x01\x00',
            b'\x61\xff', b'\x62\xc0\x80',b'\x63\xed\xa0\x80', b'\x64\xf4\x90\x80\x80',
            b'\x59\x10\x01'+b'a'*4097, b'\x79\x10\x01'+b'a'*4097, b'x'*4106,
        )
        operations=[f"l({x!r})" for x in outside]+[
            'd()', 'd(1,True)', 'd(1,canonical=1)', 'd(1,tag_hook=None)',
            'd(1,canonical=True,canonical=False)','d(*[1])',
            'd(1.0)','d([1])','d({"a":1})','d(1j)',
            'd(18446744073709551616)','d(-18446744073709551617)','d(+18446744073709551616)',
            'd("\\ud800")', 'd('+repr('a'*4097)+')', 'd('+repr(b'a'*4097)+')',
            'l()', 'l("abc")', 'l(1)', 'l(b"\\x01",1)','l(b"\\x01",tag_hook=None)',
            'l(*[b"\\x01"])','x=b"\\x01"\nl(x)', 'l(d(1))',
            'c.dump(1,"MUST_NOT_EXIST")','c.load("MUST_NOT_EXIST")',
            'd(open("MUST_NOT_EXIST","w"))','from cbor2 import *','from cbor2 import CBORTag',
            'import cbor2 as print','from cbor2 import loads as __builtins__','d=2','c=2',
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n',encoding='utf-8')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,converter,src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED' and b'Traceback' not in rejected.stderr,(stmt,arg,rejected.stdout,rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        for v,token in ((MAX+1,b'cbor2 integer outside supported primitive domain'),(MIN-1,b'cbor2 integer outside supported primitive domain'),('é'*2049,b'cbor2 scalar payload exceeds 4096 bytes'),(b'a'*4097,b'cbor2 scalar payload exceeds 4096 bytes')):
            src.write_text(HEADER+f"x={v!r}\nprint(d(x,canonical=True))\n",encoding='utf-8')
            tr=run([sys.executable,converter,src,'-o',rust],folder);require(tr)
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,env|{'PATH':''})
                assert got.returncode!=0 and not got.stdout and token in got.stderr and b'input.py:4:' in got.stderr,(v,got.stdout,got.stderr)
                caps+=1
        src.write_text('print(1)\n');a=run([sys.executable,converter,src],folder);require(a)
        for header in ('import cbor2\n','import cbor2 as C\n','from cbor2 import dumps\n','from cbor2 import loads as L\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b'mod py_cbor2' not in b.stdout
    print(f'PASS cbor2: {len(docs)} reference scalar cases, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {rejects} atomic rejects, {caps} dynamic caps, 4 inert imports')

if __name__=='__main__':main()
