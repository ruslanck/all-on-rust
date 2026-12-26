"""Pinned webencodings 0.6.1 name lookup parity through real Rust binaries."""
from __future__ import annotations
import argparse,ast,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PIN="7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b"
TABLE_PIN="910e9cca23c84d58824c6dea4fba3a27947fa077adfa3841cdc9293168d27277"
LICENSE_PIN="e06ef33485e7498ad592887c41fa79cc8a7fecde576c7210e11bfdddef58040e"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import webencodings as w\nfrom webencodings import lookup as l\n"
ERROR=b"AttributeError: 'NoneType' object has no attribute 'name'"
CAP=b"webencodings label exceeds 4096 UTF-8 bytes"

def table(wheel):
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN
    with ZipFile(wheel) as z:
        source=z.read("webencodings/labels.py")
        assert hashlib.sha256(source).hexdigest()==TABLE_PIN
        assert hashlib.sha256(z.read("webencodings-0.6.1.dist-info/licenses/LICENSE")).hexdigest()==LICENSE_PIN
    data=ast.literal_eval(next(n.value for n in ast.parse(source).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="LABELS"))
    assert len(data)==228 and len(set(data.values()))==40
    return data

def labels(wheel):
    data=table(wheel)
    rng=random.Random(1732026)
    for k in sorted(data):
        yield k
        yield k.upper()
        yield " \t\r\n\f"+k.upper()+"\f\n\r\t "
        yield "".join(c.upper() if rng.randrange(2) else c for c in k)
    yield " "*(4096-5)+"utf-8"
    yield "utf-8"+"\t"*(4096-5)
    yield "\t"*(2048-5)+"ascii"+" "*(4096-2048)
    yield "x-user-defined"
    yield "ISO-2022-CN-EXT"
    yield " LATIN1 "

def success_source(items):
    return HEADER+"""def produce(label: str) -> str:
    print("once")
    return label
"""+''.join(f"v={x!r}\nprint({'w.lookup' if i%2 else 'l'}(produce(v)).name)\n" for i,x in enumerate(items))

def unknown():
    yield from ("", " ", "\t\r\n\f", "utf_8", "utf-32", "utf16le", "cp932", "cp949",
                "ut f-8","utf-8\x00","\x00utf-8", "utf-8\v","\vutf-8","\u0085utf-8","utf-8\u00a0",
                "utf-８","ＵＴＦ-８","utf-8\u200b","utf-8\u2000","utf-8\u3000","utf-8\u2028",
                "\ufeffutf-8","Koi8-r","ſhift_jis","😃","я","\U0010ffff","x"*4096,"é"*2048)
    # Include deterministic representative unknown Unicode and ASCII controls
    # without using surrogate codepoints that Rust strings cannot represent.
    for c in [0x1,0x1c,0x7f,0x80,0xa0,0x100,0x17f,0x20ac,0x212a,0x3000,0xfffd,0x10000]:
        yield chr(c)+"utf-8"

def rejected():
    return [
        'l()','l("utf-8")','l("utf-8").codec_info','l("utf-8").name()',
        'l("utf-8","ascii").name','l(label="utf-8").name','l("utf-8",default="ascii").name',
        'l(*["utf-8"]).name','l(b"utf-8").name','l(123).name','l(True).name','l(None).name',
        'l(["utf-8"]).name','l({"utf-8":1}).name','l("\\ud800").name',
        'l(open("MUST_NOT_EXIST","w")).name','w.decode(b"hi","utf-8")','w.encode("hello")',
        'w.UTF8','from webencodings import *','from webencodings import Encoding',
        'from webencodings import decode','import webencodings as print',
        'from webencodings import lookup as __builtins__','l=2','w=2',
    ]

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc")
    args=parser.parse_args();wheel=args.reference.resolve();items=list(labels(wheel))
    rustc=shutil.which(args.rustc);assert rustc;converter=args.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    refenv=env|{"PYTHONPATH":str(wheel)}
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    total=runs=errors=caps=rejects=0;sha=hashlib.sha256();errsha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-webencodings-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native"
        probe=run([sys.executable,"-S","-c","import webencodings,sys; print(webencodings.__version__); assert sys.argv[1] in webencodings.__file__",wheel],folder,refenv);require(probe);assert probe.stdout==b"0.6.1\n"
        for start in range(0,len(items),48):
            src.write_text(success_source(items[start:start+48]))
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr)
            code=rust.read_bytes();assert b"mod py_webencodings" in code and b"BSD 3-Clause License" in code and b"Copyright (c) 2012, Simon Sapin" in code
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert got.stdout==want.stdout and not got.stderr,(start,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout);sha.update(got.stdout)
        for label in list(unknown())+[" "*4091+"utf-8"+" ","é"*2049]:
            src.write_text(success_source([label]))
            capped=len(label.encode())>4096
            if not capped:
                want=run([sys.executable,"-S",src],folder,refenv)
                assert want.returncode==1 and want.stderr.splitlines()[-1]==ERROR and want.stdout==b"once\n",(label,want.stdout,want.stderr)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr)
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""})
                assert got.returncode==1 and got.stdout==b"once\n" and got.stderr.rstrip().endswith(CAP if capped else ERROR),(label,flags,got.stdout,got.stderr)
                if capped:caps+=1
                else:errors+=1;errsha.update(got.stdout+ERROR+b"\n")
        for stmt in rejected():
            src.write_text(HEADER+stmt+"\n")
            for mode in ("stdout","absent","existing"):
                rust.unlink(missing_ok=True)
                if mode=="existing":rust.write_bytes(b"UNCHANGED")
                got=run([sys.executable,converter,src,*([] if mode=="stdout" else ["-o",rust])],folder)
                assert got.returncode and not got.stdout and b"Traceback" not in got.stderr,(stmt,mode,got.stdout,got.stderr)
                if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
                else:assert not rust.exists()
                assert not (folder/"MUST_NOT_EXIST").exists()
                rejects+=1
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for header in ("import webencodings\n","import webencodings as W\n","from webencodings import lookup\n","from webencodings import lookup as L\n"):
            src.write_text(header+"print(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_webencodings" not in b.stdout
    print(f"PASS webencodings: {len(items)} reference labels, {runs} successful actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {errors} exact error binaries SHA {errsha.hexdigest()}, {caps} cap binaries, {rejects} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
