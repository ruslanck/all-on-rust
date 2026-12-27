"""Pinned bsdiff4 bounded immediate roundtrip and genuine BSDIFF40 wire proof."""
import argparse,bz2,hashlib,os,random,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PINS={"bsdiff4-1.4.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl":"61ef68db8fb42c084850aeedb8331b247dba60eccf3dfdc26295d6d622b2296d"}
ROOT=Path(__file__).resolve().parents[1]
HEADER="import bsdiff4\nimport bsdiff4 as b\nfrom bsdiff4 import diff as D, patch as P\n"
def cases():
    simple=[b'',b'abc',b'ABC',b'a'*256,bytes(range(256)),bytes(range(255,-1,-1)),bytes([0,255])*128,b"\\'\x00\n\xff"]
    yield from ((a,b) for a in simple for b in simple)
    for i in range(256):
        yield (bytes([i]),bytes([(i+129)%256]))
        yield (bytes([i])*256,bytes([(i+11)%256])*256)
    rng=random.Random(2182026)
    for i in range(400):
        a=rng.randbytes(rng.randrange(257));b=rng.randbytes(rng.randrange(257))
        yield a,b
    for n in (1,2,3,4,5,49,50,51,127,128,255,256):
        a=bytes(range(n));yield a, bytes((i+1)%256 for i in a)
        yield a,a
def expr(old,new,i=0):
    p,d=(("P","D"),("b.patch","b.diff"),("bsdiff4.patch","bsdiff4.diff"))[i%3]
    return f"{p}({old!r},{d}({old!r},{new!r}))"
def static_rejects():
    return ["print(D(b'a',b'b'))\n","x=D(b'a',b'b')\nprint(x)\n","print(P(b'a',b'BSDIFF40'))\n",
            "print(P(b'a',D(b'b',b'c')))\n","print(P('a',D('a',b'b')))\n","print(P(b'a',D(b'a','b')))\n",
            "print(P(b'a',D(b'a',257)))\n","print(P(b'a',D(b'a',b'b',b'c')))\n","print(P(b'a',D(b'a')))\n",
            "print(P(b'a',D(old=b'a',new=b'b')))\n","print(P(old=b'a',patch=D(b'a',b'b')))\n",
            "print(P())\n","print(P(b'a',D(b'a',b'b'),b'x'))\n",
            "x=b'a'\nprint(P(x,D(x,b'b')))\n","x=b'b'\nprint(P(b'a',D(b'a',x)))\n",
            "print(P(b'a'+b'b',D(b'ab',b'c')))\n","print(P(b'a', D(b'a',b'b'*4)))\n",
            f"print({expr(b'x'*257,b'')})\n",f"print({expr(b'',b'x'*257)})\n",
            "print(b.file_diff('a','b','c'))\n","print(b.file_patch('a','b','c'))\n",
            "from bsdiff4 import *\nprint(1)\n","from bsdiff4 import patch as print\nprint(1)\n",
            "D=1\nprint(P(b'a',D(b'a',b'b')))\n","P=1\nprint(P(b'a',D(b'a',b'b')))\n",
            "b=1\nprint(b.patch(b'a',b.diff(b'a',b'b')))\n","x=P\nprint(x(b'a',D(b'a',b'b')))\n",
            "print(b.diff4(b'a',b'b'))\n"]
def rustbytes(b):return 'b"'+''.join(f'\\x{x:02x}' for x in b)+'"'
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    wheels=[a.reference.resolve()/n for n in PINS]
    for w in wheels:assert hashlib.sha256(w.read_bytes()).hexdigest()==PINS[w.name],w
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    docs=list(cases());runs=total=static_count=0;sha=hashlib.sha256();wire_sha=hashlib.sha256();wire_bytes=0
    with tempfile.TemporaryDirectory(prefix="aor-bsdiff4-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        with ZipFile(wheels[0]) as z:
            for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
            z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import bsdiff4,sys,importlib.metadata as m; assert sys.argv[1] in bsdiff4.__file__; print(m.version('bsdiff4'))",deps],folder,refenv);require(probe)
        assert probe.stdout==b"1.4.4\n"
        for start in range(0,len(docs),64):
            batch=docs[start:start+64];statements=[]
            for i,(old,new) in enumerate(batch):
                x=expr(old,new,i)
                if i%7==0:
                    statements.append(f"x={x}\nprint(x)\nprint(len(x))\nprint(x=={new!r})\n")
                else:statements.append(f"print({x})\n")
            src.write_text(HEADER+"".join(statements))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_bsdiff4" in rust.read_bytes() and b"mod py_bz2" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout==want.stdout,(start,flags,got.stdout[-200:],want.stdout[-200:])
                sha.update(got.stdout);total+=len(got.stdout);runs+=1
        for stmt in static_rejects():
            src.write_text(HEADER+stmt)
            for mode in ("stdout","absent","existing"):
                rust.unlink(missing_ok=True)
                if mode=="existing":rust.write_bytes(b"UNCHANGED")
                got=run([sys.executable,converter,src,*([] if mode=="stdout" else ["-o",rust])],folder)
                assert got.returncode and not got.stdout and b"Traceback" not in got.stderr,(stmt[:200],mode,got.stdout[-800:],got.stderr)
                if mode=="existing":assert rust.read_bytes()==b"UNCHANGED"
                else:assert not rust.exists()
                static_count+=1
        # Direct genuine emitted-format audit of real modules and application,
        # official patch only invoked on independently checked synthetic wires.
        native=converter.parent/"native"
        mods={"py_bytes":"bytes.rs","py_bz2":"bz2.rs","py_bsdiff4":"bsdiff4.rs"}
        text='const PY_SOURCE:&str="direct-bsdiff4";\n'+(converter.parent/"runtime.rs").read_text()+"\n"+"\n".join(f'#[path={str(native/f)!r}] mod {m};'.replace("'",'"') for m,f in mods.items())
        text+="\nfn main(){\nuse std::io::{BufRead,Write}; let mut out=std::io::stdout().lock();\nfor line in std::io::stdin().lock().lines(){let line=line.unwrap();let mut x=line.split(\":\");let decode=|s:&str| -> Vec<u8>{(0..s.len()).step_by(2).map(|i|u8::from_str_radix(&s[i..i+2],16).unwrap()).collect()};let a=decode(x.next().unwrap());let b=decode(x.next().unwrap());let wire=py_bsdiff4::build(&a,&b).unwrap();assert_eq!(py_bsdiff4::apply(&a,&wire).unwrap(),b);assert!(py_bsdiff4::apply(&a,&wire[..wire.len()-1]).is_err());let mut bad=wire.clone();bad[0]^=1;assert!(py_bsdiff4::apply(&a,&bad).is_err());out.write_all(&(wire.len() as u32).to_le_bytes()).unwrap();out.write_all(&wire).unwrap();}\nassert!(py_bsdiff4::build(&[0;257],b\"\").is_err());assert!(py_bsdiff4::build(b\"\",&[0;257]).is_err());}\n"
        rust.write_text(text)
        inputs="".join(f"{a.hex()}:{b.hex()}\n" for a,b in docs).encode()
        # Validate canonical sections independently before feeding official patch.
        verifier=folder/"verify.py";verifier.write_text("""import sys,bsdiff4,json
for line in sys.stdin:
 a,b,w=map(bytes.fromhex,json.loads(line))
 assert bsdiff4.patch(a,w)==b
 assert bsdiff4.patch(a,bsdiff4.diff(a,b))==b
print('OK')
""")
        exact=None
        for flags in ([],["-O"]):
            require(run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder))
            got=subprocess.run([exe],cwd=folder,env=env|{"PATH":""},input=inputs,capture_output=True,timeout=180);require(got);assert not got.stderr
            pos=0;lines=[]
            import json
            for old,new in docs:
                ln=struct.unpack_from("<I",got.stdout,pos)[0];pos+=4;wire=got.stdout[pos:pos+ln];pos+=ln
                assert len(wire)==ln and 32<=ln<=2048 and wire.startswith(b"BSDIFF40")
                c,d,n=struct.unpack_from("<QQQ",wire,8);assert n==len(new) and 0<c<=1024 and 0<d<=1024 and 32+c+d<ln
                ctl=bz2.decompress(wire[32:32+c]);delta=bz2.decompress(wire[32+c:32+c+d]);extra=bz2.decompress(wire[32+c+d:])
                overlap=min(len(old),len(new));assert ctl==struct.pack("<QQQ",overlap,len(new)-overlap,0)
                assert delta==bytes((x-y)%256 for x,y in zip(new,old)) and extra==new[overlap:]
                lines.append(json.dumps([old.hex(),new.hex(),wire.hex()]))
            assert pos==len(got.stdout)
            proof=subprocess.run([sys.executable,"-S",verifier],cwd=folder,env=refenv,input=("\n".join(lines)+"\n").encode(),capture_output=True,timeout=180);require(proof);assert proof.stdout==b"OK\n" and not proof.stderr
            if exact is None:exact=got.stdout
            else:assert exact==got.stdout
            wire_sha.update(got.stdout);wire_bytes+=len(got.stdout)
        for text in ("import bsdiff4\nprint(1)\n","from bsdiff4 import diff,patch\nprint(1)\n"):
            src.write_text(text);require(run([sys.executable,converter,src,"-o",rust],folder));assert b"mod py_bsdiff4" not in rust.read_bytes()
    print(f"PASS {len(docs)} safe pairs/{runs} actual binaries/{total} exact stdout bytes SHA{sha.hexdigest()}, {static_count} atomic rejects; {len(docs)} genuine native wires per mode, {wire_bytes} protocol bytes SHA{wire_sha.hexdigest()} independent bz2 and official patch")
if __name__=="__main__":main()
