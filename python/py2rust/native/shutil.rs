// Native subset: Linux x86_64, owner-private cwd, regular files, exclusive new destination.
// All file operations occur only at execution of copyfile, never translation.
use super::py_rt::{fail, Pos};
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
mod linux {
    use super::{fail, Pos};
    use std::{ffi::{CString, c_char, c_int, c_uint},
        fs::{File, Metadata}, io::{self, Read, Write},
        os::{fd::{AsRawFd, FromRawFd}, unix::fs::MetadataExt}};

    const O_WRONLY: c_int = 1;
    const O_CREAT: c_int = 0o100;
    const O_EXCL: c_int = 0o200;
    const O_DIRECTORY: c_int = 0o200000;
    const O_NOFOLLOW: c_int = 0o400000;
    const O_CLOEXEC: c_int = 0o2000000;
    const O_PATH: c_int = 0o10000000;
    const LOOKUP: c_int = O_PATH | O_NOFOLLOW | O_CLOEXEC;
    const MAX_BYTES: u64 = 16 * 1024 * 1024;
    extern "C" {
        fn geteuid() -> c_uint;
        fn umask(mask: c_uint) -> c_uint;
        fn open(path: *const c_char, flags: c_int, ...) -> c_int;
        fn openat(fd: c_int, name: *const c_char, flags: c_int, ...) -> c_int;
    }
    fn owned_private_dir(m: &Metadata) -> bool {
        m.is_dir() && m.uid() == unsafe { geteuid() } && m.mode() & 0o7777 == 0o700
    }
    fn same(a: &Metadata, b: &Metadata) -> bool {
        a.dev() == b.dev() && a.ino() == b.ino()
    }
    fn from_fd(fd: c_int) -> io::Result<File> {
        if fd < 0 { Err(io::Error::last_os_error()) }
        else { Ok(unsafe {File::from_raw_fd(fd)}) }
    }
    fn basename(name: &str, pos: Pos) -> CString {
        if name.is_empty() || name.len() > 255 || name == "." || name == ".." ||
            name.contains('/') || name.contains('\0') {
            fail(pos, "shutil.copyfile requires nonempty basenames of at most 255 UTF-8 bytes");
        }
        CString::new(name).unwrap()
    }
    fn lookup(parent: &File, name: &CString) -> io::Result<File> {
        from_fd(unsafe { openat(parent.as_raw_fd(), name.as_ptr(), LOOKUP) })
    }
    fn meta(file: &File, pos: Pos) -> Metadata {
        file.metadata().unwrap_or_else(|_| fail(pos, "shutil.copyfile cannot verify file identity"))
    }
    fn access_error(pos: Pos, err: io::Error, fallback: &str) -> ! {
        if err.kind() == io::ErrorKind::PermissionDenied {
            fail(pos, "PermissionError: shutil.copyfile permission denied");
        }
        fail(pos, fallback)
    }
    pub fn copyfile(src: String, dst: String, pos: Pos) -> String {
        let src_name = basename(&src, pos);
        let dst_name = basename(&dst, pos);
        let parent = from_fd(unsafe { open(b".\0".as_ptr().cast(), LOOKUP | O_DIRECTORY) })
            .unwrap_or_else(|_| fail(pos, "shutil.copyfile requires private cwd (0700, owner)"));
        if !owned_private_dir(&meta(&parent, pos)) {
            fail(pos, "shutil.copyfile requires private cwd (0700, owner)");
        }
        let source = lookup(&parent, &src_name).unwrap_or_else(|err| {
            if err.kind() == io::ErrorKind::NotFound {
                fail(pos, "FileNotFoundError: source file does not exist");
            }
            access_error(pos, err, "shutil.copyfile cannot inspect source")
        });
        let source_meta = meta(&source, pos);
        if !source_meta.is_file() {
            fail(pos, "shutil.copyfile requires a regular source file without symlinks");
        }
        // Check a possible same-file destination without following any link or
        // opening a device for I/O. Other existing entries are always refused.
        match lookup(&parent, &dst_name) {
            Ok(existing) => {
                if same(&source_meta, &meta(&existing, pos)) {
                    fail(pos, "SameFileError: source and destination are the same file");
                }
                fail(pos, "FileExistsError: destination already exists");
            }
            Err(err) if err.kind() == io::ErrorKind::NotFound => {}
            Err(err) => access_error(pos, err, "shutil.copyfile cannot inspect destination"),
        }
        if source_meta.len() > MAX_BYTES {
            fail(pos, "shutil.copyfile source exceeds 16777216 bytes");
        }
        // Reopen the already-verified inode from its O_PATH descriptor, not
        // the supplied pathname. This requires the normal Linux procfs.
        let mut reader = File::open(format!("/proc/self/fd/{}", source.as_raw_fd()))
            .unwrap_or_else(|err| access_error(pos, err, "shutil.copyfile cannot reopen verified source via procfs"));
        let opened = meta(&reader, pos);
        if !opened.is_file() || !same(&source_meta, &opened) {
            fail(pos, "shutil.copyfile source identity changed");
        }
        let mut data = Vec::new();
        (&mut reader).take(MAX_BYTES + 1).read_to_end(&mut data)
            .unwrap_or_else(|err| access_error(pos, err, "shutil.copyfile source read failed"));
        if data.len() as u64 > MAX_BYTES {
            fail(pos, "shutil.copyfile source exceeds 16777216 bytes");
        }
        if !owned_private_dir(&meta(&parent, pos)) {
            fail(pos, "shutil.copyfile private cwd identity or mode changed");
        }
        // Generated programs are single threaded. Preserve the process mask;
        // refuse masks that would prevent a private owner-rw destination.
        let mask = unsafe { umask(0o077) };
        unsafe { umask(mask); }
        if mask & 0o600 != 0 {
            fail(pos, "shutil.copyfile requires an umask permitting owner-rw");
        }
        let mut target = from_fd(unsafe {
            openat(parent.as_raw_fd(), dst_name.as_ptr(),
                O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0o600 as c_uint)
        }).unwrap_or_else(|err| {
            if err.kind() == io::ErrorKind::AlreadyExists {
                fail(pos, "FileExistsError: destination already exists");
            }
            access_error(pos, err, "shutil.copyfile destination creation failed")
        });
        let created = meta(&target, pos);
        if !created.is_file() || created.uid() != unsafe { geteuid() } ||
            created.mode() & 0o7777 != 0o600 || created.nlink() != 1 {
            fail(pos, "shutil.copyfile cannot verify exclusive private destination");
        }
        // No unlink/rename on error: leave only the file this call created,
        // never risk removing an unrelated replacement.
        target.write_all(&data)
            .unwrap_or_else(|err| access_error(pos, err, "shutil.copyfile destination write failed (partial file may remain)"));
        let current = lookup(&parent, &dst_name).unwrap_or_else(|_| fail(pos, "shutil.copyfile destination identity changed"));
        let final_meta = meta(&target, pos);
        if !same(&final_meta, &meta(&current, pos)) || final_meta.nlink() != 1 ||
            final_meta.mode() & 0o7777 != 0o600 || final_meta.uid() != unsafe { geteuid() } ||
            final_meta.len() != data.len() as u64 || !owned_private_dir(&meta(&parent, pos)) {
            fail(pos, "shutil.copyfile destination identity or size changed");
        }
        dst
    }
}
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
pub use linux::copyfile;
#[cfg(not(all(target_os = "linux", target_arch = "x86_64")))]
pub fn copyfile(_: String, _: String, pos: Pos) -> String {
    fail(pos, "shutil.copyfile requires Linux x86_64")
}
