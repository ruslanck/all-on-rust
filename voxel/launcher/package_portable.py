#!/usr/bin/env python3
"""Package prebuilt x64 Windows game and launcher together (development tool, not shipped as code).

Build both crates with `cargo build --locked --release --target <target>` first, using Rust 1.96.0.
All dependency license records come from the already-resolved, local Cargo registry. No downloads.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile


HERE = Path(__file__).resolve().parent
GAME = HERE.parent
PREFIX = "Voxel Trail/"
BINARIES = ("voxel-trail-launcher.exe", "voxel-trail.exe")
LEGAL = ("LICENSE", "LICENCE", "COPYING", "COPYRIGHT", "NOTICE", "UNLICENSE")
START = """VOXEL TRAIL • 0.1.0 • Windows x64

1. Распакуйте архив целиком. Оставьте оба EXE в одной папке.
2. Откройте voxel-trail-launcher.exe. Это портативный лаунчер, не установщик.
3. Выберите мир. «Свой мир» позволяет задать собственное имя/сид. Нажмите «Играть».
4. Когда откроется окно игры, нажмите Enter. WASD — ходьба, мышь — обзор,
   пробел — прыжок, Shift — бег, левая / правая кнопки — сломать / поставить блок.
   1–7 — выбор блока, F5 — сохранить, Esc — меню, Save & exit — сохранить и выйти.

Сохранения лаунчера: %LOCALAPPDATA%\\VoxelTrail\\worlds
Не запускайте две копии игры с одним и тем же миром одновременно.

Java, Rust/Cargo и аккаунт не нужны. Нужен рабочий графический драйвер OpenGL.
Это самостоятельная творческая песочница с оригинальным кодом и текстурами,
не Minecraft Java Edition 1.20.1. Сохранения и серверы Minecraft несовместимы.
Подробности: README.md и LAUNCHER.md; сторонние компоненты перечислены в licenses/.
"""
MIT_BODY = """Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def pe_x64(data):
    if len(data) < 64 or data[:2] != b"MZ":
        return False
    p = struct.unpack_from("<I", data, 0x3C)[0]
    if p + 26 > len(data) or data[p:p + 4] != b"PE\0\0":
        return False
    machine = struct.unpack_from("<H", data, p + 4)[0]
    flags, magic = struct.unpack_from("<HH", data, p + 22)
    return machine == 0x8664 and magic == 0x20B and bool(flags & 2) and not (flags & 0x2000)


def cargo_packages(manifest, target):
    output = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--offline", "--locked",
         "--filter-platform", target, "--manifest-path", str(manifest)],
        check=True, stdout=subprocess.PIPE,
    )
    return {p["id"]: p for p in json.loads(output.stdout)["packages"] if p["source"] is not None}


def notices(packages):
    entries = {}
    index = ["Declared Cargo licenses from both locked dependency graphs (including build dependencies).",
             "This inventory does not relicense any package or the original game source.", ""]
    winapi = next((Path(p["manifest_path"]).parent for p in packages if p["name"] == "winapi"), None)
    for p in sorted(packages, key=lambda x: (x["name"], x["version"])):
        name, version = p["name"], p["version"]
        root = Path(p["manifest_path"]).parent
        prefix = f"licenses/{name}-{version}/"
        index.append(f"{name} {version}: {p['license'] or 'see package license file'} | {p.get('repository') or p.get('homepage') or ''}")
        collected = []
        for item in sorted(root.iterdir()):
            if item.name.upper().startswith(LEGAL):
                collected.extend([item] if item.is_file() else sorted(f for f in item.rglob("*") if f.is_file()))
        if p.get("license_file"):
            candidate = root / p["license_file"]
            if candidate.is_file() and candidate.resolve().is_relative_to(root.resolve()):
                collected.append(candidate)
        for item in collected:
            if not item.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"outside package license: {item}")
            entries[prefix + item.relative_to(root).as_posix()] = item.read_bytes()
        if not collected:
            if name == "quad-rand" and p.get("license") == "MIT":
                # Its published crate declares MIT but omits a standalone LICENSE file.
                entries[prefix + "MIT.txt"] = ("quad-rand. Author listed by upstream: not-fl3.\n"
                    "https://github.com/not-fl3/quad-rand\nLicense declared in the crate's Cargo.toml: MIT.\n\n" + MIT_BODY).encode()
            elif name.startswith("winapi-") and winapi is not None:
                for lic in ("LICENSE-APACHE", "LICENSE-MIT"):
                    entries[prefix + lic] = (winapi / lic).read_bytes()
            else:
                raise ValueError(f"no packaged license found for {name}-{version}; review before release")
    entries['licenses/DEPENDENCIES.txt'] = ("\n".join(index) + "\n").encode()
    return entries


def package(args):
    entries = {"START-HERE.txt": START.replace("\n", "\r\n").encode("utf-8-sig"),
               "README.md": (GAME / "README.md").read_bytes(), "LAUNCHER.md": (HERE / "README.md").read_bytes()}
    for name in BINARIES:
        b = (args.bin_dir / name).read_bytes()
        if not pe_x64(b):
            raise ValueError(f"not an x64 Windows executable: {name}")
        entries[name] = b
    rust = subprocess.check_output(["rustc", "--version"], text=True).strip()
    if rust.split()[:2] != ["rustc", "1.96.0"]:
        raise ValueError(f"release Rust must match bundled runtime notices (1.96.0), got: {rust}")
    packages = cargo_packages(GAME / "Cargo.toml", args.target)
    packages.update(cargo_packages(HERE / "Cargo.toml", args.target))
    entries.update(notices(packages.values()))
    for name in ("ProggyClean/LICENSE", "Rust-1.96.0/LICENSE-APACHE", "Rust-1.96.0/LICENSE-MIT", "Rust-1.96.0/COPYRIGHT"):
        if not (HERE / "notices" / name).is_file():
            raise ValueError(f"missing bundled notice: {name}")
    for f in sorted((HERE / "notices").rglob("*")):
        if f.is_file():
            entries["licenses/" + f.relative_to(HERE / "notices").as_posix()] = f.read_bytes()
    if args.target.endswith("-gnu"):
        if not args.mingw_notices:
            raise ValueError("a GNU build must provide --mingw-notices (Debian usr/share/doc)")
        for name in ("mingw-w64-common", "gcc-mingw-w64-x86-64-win32-runtime"):
            entries[f"licenses/MinGW/{name}-copyright.txt"] = (args.mingw_notices / name / "copyright").read_bytes()
    entries["SHA256SUMS.txt"] = ("".join(f"{hashlib.sha256(entries[n]).hexdigest()}  {n}\n" for n in BINARIES)).encode()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        part = Path(temp) / "release.zip"
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for name, data in sorted(entries.items()):
                # Use a fixed timestamp for repeat packaging from identical inputs.
                info = zipfile.ZipInfo(PREFIX + name, date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 0
                z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(part) as z:
            if z.testzip() is not None or len(z.namelist()) != len(entries):
                raise ValueError("ZIP integrity check failed")
            if any(z.read(PREFIX + n) != entries[n] for n in BINARIES):
                raise ValueError("packaged executables differ")
        part.replace(args.output)
    print(f"{args.output} ({len(entries)} entries) SHA-256 {hashlib.sha256(args.output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--target", choices=["x86_64-pc-windows-msvc", "x86_64-pc-windows-gnu"], default="x86_64-pc-windows-msvc")
    parser.add_argument("--mingw-notices", type=Path)
    package(parser.parse_args())
