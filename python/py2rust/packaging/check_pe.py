"""Audit PE32+ x64 import tables of locally built executables.
No third-party packages, shell execution or network.
"""
import pathlib
import struct
import sys

SYSTEM = {
    "advapi32.dll", "bcrypt.dll", "bcryptprimitives.dll", "comctl32.dll",
    "comdlg32.dll", "crypt32.dll", "dbghelp.dll", "gdi32.dll", "imm32.dll",
    "iphlpapi.dll", "kernel32.dll", "kernelbase.dll", "msvcrt.dll", "ntdll.dll",
    "ole32.dll", "oleaut32.dll", "psapi.dll", "rpcrt4.dll", "secur32.dll",
    "shell32.dll", "shlwapi.dll", "synchronization.dll", "ucrtbase.dll",
    "user32.dll", "userenv.dll", "version.dll", "winhttp.dll", "winmm.dll",
    "ws2_32.dll", "wsock32.dll",
}

def inspect(path):
    b = pathlib.Path(path).read_bytes()
    def u16(p): return struct.unpack_from("<H", b, p)[0]
    def u32(p): return struct.unpack_from("<I", b, p)[0]
    assert b[:2] == b"MZ", path
    pe = u32(60)
    assert b[pe:pe+4] == b"PE\0\0" and u16(pe+4) == 0x8664, path
    sections = u16(pe+6)
    optional_size = u16(pe+20)
    optional = pe+24
    assert u16(optional) == 0x20B and optional_size >= 128, path
    dirs = u32(optional+108)
    assert dirs >= 2, path
    section_table = optional+optional_size
    def from_rva(rva, size=1):
        for j in range(sections):
            p = section_table+40*j
            length, start, raw_size, fileoff = struct.unpack_from("<IIII", b, p+8)
            offset = rva-start
            if 0 <= offset and offset+size <= raw_size and fileoff+offset+size <= len(b):
                return fileoff+offset
        raise ValueError(f"{path}: unmapped RVA {rva:#x}")
    def cstring(rva):
        start = from_rva(rva)
        end = b.find(b"\0",start,min(start+512,len(b)))
        assert end>=start, path
        return b[start:end].decode("ascii").lower()
    imports = []
    rva, size = struct.unpack_from("<II",b,optional+112+8)
    if rva:
        assert 20 <= size <= 1000000, path
        p=from_rva(rva,20)
        for i in range(size//20+1):
            values=struct.unpack_from("<IIIII", b, p+20*i)
            if not any(values):break
            imports.append(cstring(values[3]))
        else: raise ValueError(f"{path}: unterminated import table")
    # Delay-loaded imports must not conceal a toolchain dependency.
    if dirs > 13 and optional_size >= 112 + 14*8:
        delayed_rva, delayed_size=struct.unpack_from("<II",b,optional+112+13*8)
        if delayed_rva or delayed_size:
            raise ValueError(f"{path}: unexpected delay-load import table")
    unexpected=[x for x in imports if x not in SYSTEM and not x.startswith(("api-ms-win-","ext-ms-win-"))]
    assert not unexpected, (path, unexpected)
    print(f"{pathlib.Path(path).name}: PE32+ x86_64, system imports only: {', '.join(sorted(set(imports)))}")

if __name__ == "__main__":
    if len(sys.argv)<2: raise SystemExit("usage: check_pe.py EXECUTABLE...")
    for filename in sys.argv[1:]: inspect(filename)
