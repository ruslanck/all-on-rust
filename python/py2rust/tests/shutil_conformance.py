"""CPython vs native byte copies. All inputs disposable synthetic private dirs."""
from pathlib import Path
import os
import shutil
import stat
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENV = {"PATH": "", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
TOOLS = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONUTF8": "1"}
SOURCE = """import shutil as S
from shutil import copyfile as cp
import sys
def first() -> str:
    print("first")
    return sys.argv[1]
def second() -> str:
    print("second")
    return sys.argv[2]
if sys.argv[3] == "skip":
    print("skip")
else:
    print(cp(first(), second()))
"""

def run(cmd, cwd, env=ENV, **kw):
    return sp.run(cmd, cwd=cwd, env=env, stdout=sp.PIPE, stderr=sp.PIPE,
                  timeout=90, **kw)

def good(cmd, cwd, env=ENV, **kw):
    out = run(cmd, cwd, env, **kw)
    assert out.returncode == 0, (out.returncode, out.stdout, out.stderr)
    return out.stdout

def exercise(root, rustc, flags):
    src, rust, native = root/"test.py", root/"test.rs", root/"test"
    src.write_text(SOURCE, encoding="utf-8")
    good([sys.executable, ROOT/"py2rust.py", src, "-o", rust], root, TOOLS)
    good([rustc, "--edition=2021", *flags, rust, "-o", native], root, TOOLS)
    checks=0
    counter=0

    def folder(mode=0o700):
        nonlocal counter
        counter+=1
        d=root/f"fixture{counter}"
        d.mkdir(mode=mode)
        return d

    def call(d, a, b, skip=False, **kw):
        return run([native, src.name, a, b, "skip" if skip else "go"], d, **kw)

    for size in (0,1,255,256,257,4095,4096,4097,65535,65536,65537,16777216):
        data=(bytes(range(256))*((size+255)//256))[:size]
        for src_name,dst_name in (("source","new"),("💾.данные","копия🦀"),(".hidden","with space"),("a"*255,"b"*255)):
            oracle,d=folder(),folder()
            for item in (oracle,d):
                (item/src_name).write_bytes(data)
            ref=good([sys.executable,src,src_name,dst_name,"go"], oracle)
            act=call(d,src_name,dst_name,umask=0o022)
            assert act.returncode == 0 and act.stdout==ref,act
            assert (d/src_name).read_bytes() == (d/dst_name).read_bytes() == (oracle/dst_name).read_bytes() == data
            assert stat.S_IMODE((d/dst_name).stat().st_mode)==0o600
            assert sorted(p.name for p in d.iterdir()) == sorted((src_name,dst_name))
            checks+=1
            # Reuse the two synthetic directories no longer needed here.
            shutil.rmtree(oracle)
            shutil.rmtree(d)

    def rejected(d,a,b,token,**kw):
        nonlocal checks
        before=sorted(p.name for p in d.iterdir())
        act=call(d,a,b,**kw)
        assert act.returncode!=0 and token in act.stderr and b"test.py:" in act.stderr,act
        assert act.stdout==b"first\nsecond\n", act
        assert sorted(p.name for p in d.iterdir())==before
        checks+=1

    d=folder()
    (d/"a").write_bytes(b"synthetic source")
    (d/"b").write_bytes(b"sentinel")
    (d/"dir").mkdir()
    (d/"alias").symlink_to("a")
    (d/"dangling").symlink_to("missing")
    (d/"hard").hardlink_to(d/"a")
    os.mkfifo(d/"fifo")
    rejected(d,"a","a",b"SameFileError")
    rejected(d,"a","hard",b"SameFileError")
    for dest in ("b","dir","alias","dangling","fifo"):
        rejected(d,"a",dest,b"FileExistsError")
    assert (d/"b").read_bytes()==b"sentinel"
    for source in ("alias","dangling","dir","fifo"):
        rejected(d,source,"new",b"regular source file")
    rejected(d,"missing","new",b"FileNotFoundError")
    for bad in ("",".","..","/a","d/a","../a","a"*256,"é"*128):
        rejected(d,bad,"new",b"nonempty basenames")
        rejected(d,"a",bad,b"nonempty basenames")
    rejected(d,"a","new",b"umask",umask=0o200)
    rejected(d,"a","new",b"umask",umask=0o400)
    # Source hardlink allowed; new destination must be a distinct inode.
    act=call(d,"hard","new")
    assert act.returncode==0 and (d/"new").read_bytes()==b"synthetic source" and (d/"new").stat().st_ino!=(d/"a").stat().st_ino
    checks+=1
    oversized=folder()
    with (oversized/"a").open("wb") as file:
        file.truncate(16777217)
    rejected(oversized,"a","b",b"source exceeds 16777216 bytes")
    public=folder(0o755)
    (public/"a").write_bytes(b"x")
    rejected(public,"a","b",b"private cwd")
    for f in (d, public, oversized):
        act=call(f,"bad/name","bad/name",True)
        assert act.returncode==0 and act.stdout==b"skip\n"
        checks+=1
    # Compile-time rejection also preserves preexisting output.
    for text in ("copyfile()", "copyfile('a', 'b', follow_symlinks=False)",
                 "copyfile(src='a', dst='b')", "copyfile(1, 'b')", "copyfile('a', b'b')",
                 "copyfile(*('a', 'b'))", "copytree('a', 'b')"):
        path=root/"reject.py"
        path.write_text("from shutil import copyfile\n"+text+"\n",encoding="utf-8")
        output=root/"existing.rs"
        output.write_bytes(b"sentinel")
        out=run([sys.executable,ROOT/"py2rust.py",path,"-o",output],root,TOOLS)
        assert out.returncode!=0 and output.read_bytes()==b"sentinel",out
        checks+=1
    return checks

def main():
    if not sys.platform.startswith("linux") or os.uname().machine!="x86_64":
        print("SKIP: requires Linux x86_64")
        return
    rustc=shutil.which("rustc")
    assert rustc
    with tempfile.TemporaryDirectory(prefix="aor-shutil-test-",dir=Path.cwd()) as temp:
        for label,flags in (("debug",[]),("optimized",["-O"])):
            root=Path(temp)/label
            root.mkdir(mode=0o700)
            print(f"{label}: {exercise(root,rustc,flags)} checks passed")
if __name__=="__main__":
    main()
