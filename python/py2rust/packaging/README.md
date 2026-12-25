# Py2Rust One-click Windows x64 installer

Dedicated py2rust-oneclick CI branch. The workflow file here is copied
verbatim to .github/workflows/py2rust-oneclick-windows.yml. The existing
RustPython and voxel release workflows are not changed.

Build from a Windows x64 runner with PowerShell 7 and Inno Setup 6:

    ./python/py2rust/packaging/build.ps1 -ExpectedVersion 0.1.0 -OutDir release-assets

The CI build also adds -SmokeInstall, reserved for the disposable runner.
It builds the actual installer, installs into a path with spaces, downloads
the exact same four pinned upstream archives, verifies every installed
tool file against the build's independently staged copies, then exercises
the installed GUI launcher's --self-test and --run-file. Unsupported
input cannot execute as Python; the native runtime-failure path is also
tested. An independent native PE import audit demonstrates system-only
DLL imports. The test removes the app using its own uninstaller and checks
user data, PATH and .py associations are untouched. Release publication
requires all these checks to finish on the exact commit.

The installer contains the project's launcher, converter and metadata,
**not redistributed CPython/Rust/GNU binaries**. Inno Setup stages an
automatic one-time ~145 MB HTTPS download with pinned SHA-256, verifies
before executing, and installs private tool copies (~820 MB installed;
allow 2 GB free). Only the setup-managed temporary paths are cleaned on
retry. The exact per-file external entries are generated from the verified
archives so rollback and uninstall are handled by Inno and unrelated
user files remain. Local tools are used after installation; no manual
Python, Rustup, Cargo, MSVC, PATH or association changes are required.

See INSTALL-NETWORK.txt and THIRD-PARTY-SOURCES.md. Python 3.12.10 is the
last PSF binary release in 3.12, while prior adapter reference checks used
3.12.16; Windows release tests run the actual bundled-at-install 3.12.10
interpreter. Windows 10 1803+/11 x64 is required. The installer is unsigned.
The GUI is a frontend for the existing verified subset, not a universal
Python-to-Rust compiler.
