"""Install-time assembly of the hash-pinned PSF/Rust distributions.
No third-party packages, user source execution, PATH changes, or network;
downloads are performed and verified by Setup before this script is called.
"""
import hashlib
import json
import pathlib
import shutil
import stat
import sys
import tarfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
LOCK = json.loads((HERE / "downloads.json").read_text(encoding="utf-8"))

def file_hash(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe_parts(name):
    p=pathlib.PurePosixPath(name)
    if p.is_absolute() or not p.parts or any(t in (".","..") or ":" in t or "\\" in t or t.endswith((" ",".")) for t in p.parts):
        raise ValueError(f"unsafe archive member: {name}")
    return p.parts

def write_file(dst, source):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        # Official archive overlay may repeat a file, but never silently overwrite
        # different bytes. Compare streaming hashes.
        if not dst.is_file() or file_hash(dst) != hashlib.file_digest(source, "sha256").hexdigest():
            raise ValueError(f"unexpected archive overlap: {dst.name}")
        return
    with dst.open("xb") as out:
        shutil.copyfileobj(source, out, length=1024*1024)

def prepare(archive_dir, dest):
    archive_dir=pathlib.Path(archive_dir)
    dest=pathlib.Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("tool destination must be empty")
    dest.mkdir(parents=True, exist_ok=True)
    for artifact in LOCK["artifacts"]:
        f=archive_dir/artifact["file"]
        if file_hash(f).lower()!=artifact["sha256"]:
            raise ValueError(f"SHA256 mismatch: {f.name}")
        if f.suffix==".zip":
            with zipfile.ZipFile(f) as z:
                for m in z.infolist():
                    parts=safe_parts(m.filename)
                    if stat.S_ISLNK(m.external_attr>>16):
                        raise ValueError(f"archive symlink: {m.filename}")
                    if m.is_dir(): continue
                    with z.open(m) as stream:
                        write_file(dest/"python"/pathlib.Path(*parts), stream)
        elif f.name.endswith(".tar.xz"):
            archive_root=f.name[:-7]
            component=artifact["component"]
            with tarfile.open(f, "r|xz") as t:
                for m in t:
                    parts=safe_parts(m.name)
                    if parts[0]!=archive_root:
                        raise ValueError("unexpected archive root")
                    if m.isdir():continue
                    if not m.isfile():
                        raise ValueError(f"unexpected non-regular file: {m.name}")
                    if len(parts)==2 and parts[1] in ("COPYRIGHT","LICENSE-APACHE","LICENSE-MIT","builder-config","git-commit-hash","version"):
                        with t.extractfile(m) as stream:
                            write_file(dest/"rust"/"notices"/component/parts[-1],stream)
                    elif len(parts)>=3 and parts[1]==component and parts[2]!="manifest.in":
                        with t.extractfile(m) as stream:
                            write_file(dest/"rust"/pathlib.Path(*parts[2:]),stream)
        else:
            raise ValueError(f"unsupported archive: {f.name}")
    t=LOCK["rust_target"]
    require=[
        "python/python.exe","python/python312.dll","python/python312.zip","python/python312._pth","python/LICENSE.txt",
        "rust/bin/rustc.exe",
        f"rust/lib/rustlib/{t}/bin/self-contained/x86_64-w64-mingw32-gcc.exe",
        f"rust/lib/rustlib/{t}/bin/self-contained/ld.exe",
        f"rust/lib/rustlib/{t}/lib/self-contained/libmingw32.a",
        "rust/share/doc/rust/COPYRIGHT.html","rust/share/doc/rust/COPYRIGHT-library.html",
    ]
    for name in require:
        if not (dest/name).is_file():
            raise ValueError(f"tool distribution incomplete: {name}")
    if not list((dest/"rust/lib/rustlib"/t/"lib").glob("libstd-*.rlib")):
        raise ValueError("Rust standard library missing")
    for d in ("python","rust"):
        files=[p for p in (dest/d).rglob("*") if p.is_file()]
        print(f"{d}: {len(files)} verified archive files, {sum(p.stat().st_size for p in files)} bytes")

if __name__=="__main__":
    if len(sys.argv)!=3: raise SystemExit("usage: prepare_tools.py ARCHIVE_DIR DEST")
    prepare(sys.argv[1],sys.argv[2])
