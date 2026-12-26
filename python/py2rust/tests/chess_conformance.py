"""Pinned chess starting position/one legal initial move versus native Rust."""
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
PIN="chess-2.0.0-py3-none-any.whl"
SHA="9380ec671a1a3234cbbded1605381f5e7ff3a975fdf276b28bff1faa73c65033"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import chess\nimport chess as ch\nfrom chess import Board as B\nfrom chess import Board\n"
# Standard first-move chess rules, independently generated; not copied package data.
MOVES=sorted([f"{file}2{file}{rank}" for file in "abcdefgh" for rank in "34"]+["b1a3","b1c3","g1f3","g1h3"])
def source(moves,mode=0):
    out=[HEADER,"print(chess.Board().fen())\nprint(B().fen())\n"]
    for i,move in enumerate(moves):
        ctor=("chess.Board","ch.Board","B","Board")[(i+mode)%4]
        if (i+mode)%2:
            out.append(f"b={ctor}()\nc=b\nb.push_uci({move!r})\nprint(b.fen())\nprint(c.fen())\n")
        else:
            out.append(f"b={ctor}()\nc=b\nold=c.fen()\nc.push_uci({move!r})\nprint(b.fen())\nb={ctor}()\nprint(b.fen())\nprint(c.fen())\nprint(old)\nprint(len(c.fen()))\n")
    return "".join(out)
def illegal_moves():
    return ["a1a2","a1a3","a1b1","a2a1","a2b3","a2a5","a2a8","a2a2","a3a4","a7a5","e8e7",
            "e2f3","e2e1","e2e5","e2e8","e1e2","d1h5","c1h6","b1d2","b1b3","b1c2","g1e2","g1g3",
            "g1h2","h2g3","h2h5","h1h2","b8c6","h8h7","h8h8","a8a1","d4d5"]
def runtime_rejects():
    out=[f"b=B()\nprint(b.fen())\nb.push_uci({m!r})\nprint('after')\n" for m in illegal_moves()]
    for m in MOVES:
        out.append(f"b=B()\nc=b\nb.push_uci({m!r})\nprint(c.fen())\nc.push_uci('e7e5')\nprint('after')\n")
    return out
def static_rejects():
    b="b=B()\n"
    return [
        "b=B('8/8/8/8/8/8/8/8 w - - 0 1')\n","b=B(None)\n","b=B(chess960=True)\n","b=B(fen=None)\n",
        b+"b.push_uci('e2e')\n",b+"b.push_uci('E2E4')\n",b+"b.push_uci('i2i4')\n",b+"b.push_uci('e9e4')\n",
        b+"b.push_uci('e7e8q')\n",b+"b.push_uci('0000')\n",b+"b.push_uci('e2e4 ')\n",b+"b.push_uci(b'e2e4')\n",
        b+"b.push_uci(1)\n",b+"b.push_uci(None)\n",b+"b.push_uci()\n",b+"b.push_uci(uci='e2e4')\n",
        b+"b.push_uci('e2e4',1)\n",b+"m='e2e4'\nb.push_uci(m)\n",b+"b.push_uci('e2'+'e4')\n",
        b+"m=b.push_uci('e2e4')\n",b+"print(b.push_uci('e2e4'))\n","B().push_uci('e2e4')\n",
        b+"print(b.fen(en_passant='fen'))\n",b+"print(b.fen('fen'))\n",b+"b.reset()\n",b+"b.pop()\n",
        b+"print(b.turn)\n",b+"print(b.piece_at(0))\n",b+"print(b.legal_moves)\n",b+"print(b)\n",b+"print(str(b))\n",
        b+"print(bool(b))\n",b+"if b:\n    print(1)\n",b+"print(b==b)\n",b+"print(b is b)\n",b+"print(b is None)\n",
        b+"print(len(b))\n",b+"print(b[0])\n",b+"print(b in b)\n",b+"b.turn=True\n",
        "def f()->str:\n    b=B()\n    return b.fen()\nprint(f())\n",
        "def f()->str:\n    return B().fen()\nprint(f())\n",
        "B=1\nprint(B().fen())\n","ch=1\nprint(ch.Board().fen())\n","from chess import Board as print\nprint()\n",
        "from chess import *\nprint(1)\n","x=chess.Board\nprint(x().fen())\n","from chess import engine\nprint(1)\n",
        "__builtins__=B()\n","__annotations__=B()\n","\u0411=B()\n",b+"b=1\n"]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--converter",type=Path,default=ROOT/"py2rust.py");parser.add_argument("--rustc",default="rustc");a=parser.parse_args()
    w=a.reference.resolve()
    if w.is_dir():w=w/PIN
    assert hashlib.sha256(w.read_bytes()).hexdigest()==SHA,w
    rustc=shutil.which(a.rustc);assert rustc;converter=a.converter.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("PYTHON")};env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=env):return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-1800:])
    runs=total=static_count=runtime_count=0;sha=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="aor-chess-") as tmp:
        folder=Path(tmp);src=folder/"input.py";rust=folder/"program.rs";exe=folder/"native";deps=folder/"reference"
        with ZipFile(w) as z:
            for n in z.namelist():assert not Path(n).is_absolute() and ".." not in Path(n).parts,n
            z.extractall(deps)
        refenv=env|{"PYTHONPATH":str(deps)}
        probe=run([sys.executable,"-S","-c","import chess,sys; assert sys.argv[1] in chess.__file__; print(chess.__version__); print(' '.join(sorted(m.uci() for m in chess.Board().legal_moves)))",deps],folder,refenv);require(probe)
        assert probe.stdout==("2.0.0\n"+" ".join(MOVES)+"\n").encode(),probe.stdout
        rng=random.Random(2112026)
        batches=[MOVES,list(reversed(MOVES))]
        for _ in range(10):
            moves=list(MOVES);rng.shuffle(moves);batches.append(moves)
        for i,batch in enumerate(batches):
            src.write_text(source(batch,i))
            want=run([sys.executable,"-S",src],folder,refenv);require(want);assert not want.stderr
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);assert b"mod py_chess" in rust.read_bytes()
            src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""});require(got)
                assert not got.stderr and got.stdout==want.stdout,(i,flags,got.stdout[-200:],want.stdout[-200:])
                sha.update(got.stdout);total+=len(got.stdout);runs+=1
        for stmt in runtime_rejects():
            safe=stmt[:stmt.rindex("push_uci(")]
            # Prefix text only: exclude last push and its receiver entirely.
            safe=safe[:safe.rfind("\n")+1]
            src.write_text(HEADER+safe)
            want=run([sys.executable,"-S",src],folder,refenv);require(want)
            src.write_text(HEADER+stmt)
            tr=run([sys.executable,converter,src,"-o",rust],folder);require(tr);src.unlink()
            for flags in ([],["-O"]):
                built=run([rustc,"--edition=2021",*flags,rust,"-o",exe],folder);require(built)
                got=run([exe],folder,env|{"PATH":""})
                assert got.returncode and got.stdout==want.stdout and b"ValueError: chess Board supports only one legal initial UCI move" in got.stderr,(stmt,got.stdout,got.stderr)
                runtime_count+=1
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
        src.write_text("print(1)\n");a=run([sys.executable,converter,src],folder);require(a)
        for h in HEADER.splitlines():
            src.write_text(h+"\nprint(1)\n");b=run([sys.executable,converter,src],folder);require(b);assert a.stdout==b.stdout and b"mod py_chess" not in b.stdout
    print(f"PASS chess: all {len(MOVES)} legal moves, {len(batches)*len(MOVES)} state/alias scenarios, {runs} actual binaries, {total} exact stdout bytes, SHA {sha.hexdigest()}, {runtime_count} runtime rejects, {static_count} atomic rejects, 4 inert imports")
if __name__=="__main__":main()
