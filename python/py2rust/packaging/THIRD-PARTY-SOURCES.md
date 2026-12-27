# Third-party notices and corresponding source information

The setup executable does not redistribute CPython, Rust or GNU toolchain binaries.
During installation it downloads the exact official unmodified CPython
embeddable distribution and Rust compiler/standard-library/MinGW components
directly from python.org and static.rust-lang.org, verifies pinned SHA-256
hashes, and assembles their private installation paths. Their accompanying
licenses and copyright documentation are retained in the installed directories.
The launcher and converter are from all-on-rust; generated Python input is not
executed by CPython. No third-party PyPI packages are installed or bundled.

* CPython 3.12.10 (PSF and component licenses):
  https://www.python.org/downloads/release/python-31210/
  Source: https://www.python.org/ftp/python/3.12.10/Python-3.12.10.tar.xz .
  This is the last 3.12 Windows binary release, not the later source-only
  security release 3.12.16 used as the prior adapter reference.
* Rust 1.96.0 (MIT or Apache-2.0 plus third-party terms):
  https://static.rust-lang.org/dist/channel-rust-1.96.0.toml .
  Exact Rust source snapshot:
  https://static.rust-lang.org/dist/2026-05-28/rustc-1.96.0-src.tar.xz
  Source revision: ac68faa20c58cbccd01ee7208bf3b6e93a7d7f96 .
* Official Rust windows-gnu redistribution includes a MinGW-w64 linker driver,
  GNU binutils, and MinGW/GCC runtime libraries. Rust's exact builder recipe:
  https://github.com/rust-lang/rust/blob/ac68faa20c58cbccd01ee7208bf3b6e93a7d7f96/src/ci/scripts/install-mingw.sh .
  It uses x86_64-14.1.0-release-posix-seh-msvcrt-rt_v12-rev0.7z,
  https://github.com/niXman/mingw-builds-binaries/releases/tag/14.1.0-rt_v12-rev0 .
  Build scripts/patches: https://github.com/niXman/mingw-builds .
  GCC 14.1.0 source: https://gcc.gnu.org/pub/gcc/releases/gcc-14.1.0/gcc-14.1.0.tar.xz .
  Binutils 2.42 source: https://ftp.gnu.org/gnu/binutils/binutils-2.42.tar.xz .
  MinGW-w64 12.0.0 runtime source:
  https://github.com/mingw-w64/mingw-w64/tree/v12.0.0 .
  The GCC runtime components retain their applicable runtime library exception;
  GCC and GNU binutils retain their applicable GPL terms. The setup does not
  add restrictions to these components.
* Inno Setup is the build-only installer compiler from the Windows CI runner:
  https://jrsoftware.org/isinfo.php . Its version is logged during packaging.

Exact downloadable binary hashes are listed in downloads.json; official
upstream sources and build scripts above remain available independently of
this installer. Rust's complete distribution COPYRIGHT.html and licenses
directory are included unmodified. The upstream binary distributors provide the component license and source terms;
Setup does not republish their binary archives. Source for this package is the tested Git commit linked by the
release.
