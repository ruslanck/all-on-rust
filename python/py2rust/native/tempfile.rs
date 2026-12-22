// Linux-only, explicitly private TMPDIR. No recursive deletion, no fallback.
use super::py_rt::{fail, Pos};
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
mod linux {
    use super::{fail, Pos};
    use std::{cell::RefCell, ffi::{CString, c_char, c_int, c_uint, c_void},
        fs::{File, Metadata}, io, os::{fd::{AsRawFd, FromRawFd}, unix::{ffi::OsStrExt, fs::MetadataExt}},
        path::{Component, Path, PathBuf}};
    const O_DIRECTORY: c_int = 0o200000;
    const O_NOFOLLOW: c_int = 0o400000;
    const O_CLOEXEC: c_int = 0o2000000;
    const O_PATH: c_int = 0o10000000;
    const DIR_FLAGS: c_int = O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    const AT_REMOVEDIR: c_int = 0x200;
    extern "C" {
        fn geteuid() -> c_uint;
        fn umask(mask: c_uint) -> c_uint;
        fn getrandom(buf: *mut c_void, len: usize, flags: c_uint) -> isize;
        fn open(path: *const c_char, flags: c_int, ...) -> c_int;
        fn openat(fd: c_int, name: *const c_char, flags: c_int, ...) -> c_int;
        fn mkdirat(fd: c_int, name: *const c_char, mode: c_uint) -> c_int;
        fn unlinkat(fd: c_int, name: *const c_char, flags: c_int) -> c_int;
    }
    fn same(a: &Metadata, b: &Metadata) -> bool {
        a.is_dir() && b.is_dir() && a.dev() == b.dev() && a.ino() == b.ino()
    }
    fn private(m: &Metadata) -> bool {
        m.is_dir() && m.uid() == unsafe { geteuid() } && m.mode() & 0o7777 == 0o700
    }
    fn checked(root: &Path) -> Option<File> {
        if root == Path::new("/") || !root.is_absolute() { return None; }
        let mut parts = root.components();
        if parts.next()? != Component::RootDir { return None; }
        let mut rebuilt = PathBuf::from("/");
        let mut parent = file(unsafe { open(c"/".as_ptr(), DIR_FLAGS) })?;
        for component in parts {
            let Component::Normal(name) = component else { return None; };
            rebuilt.push(name);
            let name = CString::new(name.as_bytes()).ok()?;
            parent = file(unsafe { openat(parent.as_raw_fd(), name.as_ptr(), DIR_FLAGS) })?;
        }
        // Reject noncanonical spelling, including dot components, repeated or
        // trailing separators, and parent navigation; openat rejects symlinks.
        if rebuilt.as_os_str() != root.as_os_str() || !private(&parent.metadata().ok()?) {
            return None;
        }
        Some(parent)
    }
    fn file(fd: c_int) -> Option<File> {
        if fd < 0 { None } else { Some(unsafe {File::from_raw_fd(fd)}) }
    }
    struct Entry {
        root: PathBuf,
        parent: File,
        child: File,
        name: CString,
    }
    impl Entry {
        fn remove(self) -> bool {
            let Some(root) = checked(&self.root).and_then(|f| f.metadata().ok()) else { return false };
            let Ok(parent) = self.parent.metadata() else { return false };
            if !same(&root, &parent) { return false; }
            let Ok(child) = self.child.metadata() else { return false };
            let Some(current) = file(unsafe {openat(self.parent.as_raw_fd(), self.name.as_ptr(), DIR_FLAGS)}).and_then(|f| f.metadata().ok()) else { return false };
            if !private(&child) || !private(&current) || !same(&child, &current) { return false; }
            // Name is generated internally, relative to the original parent descriptor.
            // Against unrelated same-uid concurrent replacement there is no portable
            // atomic compare-inode-and-unlink; such mutation is outside this contract.
            unsafe { unlinkat(self.parent.as_raw_fd(), self.name.as_ptr(), AT_REMOVEDIR) == 0 }
        }
    }
    thread_local! {
        static ENTRIES: RefCell<Vec<(usize, Entry)>> = const { RefCell::new(Vec::new()) };
        static NEXT: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    }
    pub fn cleanup_all() {
        let entries = ENTRIES.with(|e| std::mem::take(&mut *e.borrow_mut()));
        for (_, entry) in entries.into_iter().rev() {
            if !entry.remove() { eprintln!("tempfile: owned empty directory cleanup refused"); }
        }
    }
    fn random_name() -> Option<CString> {
        let mut bytes = [0u8;8];
        if unsafe {getrandom(bytes.as_mut_ptr().cast(), bytes.len(), 0)} != bytes.len() as isize {
            return None;
        }
        CString::new(format!("tmp{:016x}", u64::from_ne_bytes(bytes))).ok()
    }
    pub struct Guard { id: usize, path: String, pos: Pos }
    impl Guard {
        pub fn new(pos: Pos) -> Self {
            let root = PathBuf::from(std::env::var("TMPDIR").unwrap_or_else(|_| fail(pos, "tempfile requires explicit private TMPDIR")));
            let parent = checked(&root).unwrap_or_else(|| fail(pos, "tempfile requires absolute canonical private TMPDIR (0700, owner)"));
            let root_meta = parent.metadata().unwrap_or_else(|_| fail(pos, "tempfile cannot verify private TMPDIR"));
            // The generated runtime is single-threaded. Read and restore the
            // process mask before creation, rejecting masks which would prevent
            // verifying the newly created child as owner-rwx.
            let mask = unsafe { umask(0o077) };
            unsafe { umask(mask); }
            if mask & 0o700 != 0 {
                fail(pos, "tempfile requires an umask permitting owner-rwx");
            }
            for _ in 0..128 {
                let name = random_name().unwrap_or_else(|| fail(pos, "tempfile random generation failed"));
                let path = root.join(name.to_str().unwrap());
                let path_string = path.to_str().unwrap().to_owned();
                if path_string.len() >= 4096 {
                    fail(pos, "tempfile generated path exceeds Linux pathname bound");
                }
                if unsafe {mkdirat(parent.as_raw_fd(), name.as_ptr(), 0o700)} != 0 {
                    if io::Error::last_os_error().kind() == io::ErrorKind::AlreadyExists { continue; }
                    fail(pos, "tempfile directory creation failed");
                }
                // Refuse to delete an unverified entry even on setup failure.
                let child = file(unsafe {openat(parent.as_raw_fd(), name.as_ptr(), DIR_FLAGS)})
                    .unwrap_or_else(|| fail(pos, "tempfile cannot verify created directory"));
                let entry = Entry { root, parent, child, name };
                let child_meta = entry.child.metadata().ok();
                let path_meta = file(unsafe {openat(entry.parent.as_raw_fd(), entry.name.as_ptr(), DIR_FLAGS)}).and_then(|f| f.metadata().ok());
                let root_now = checked(&entry.root).and_then(|f| f.metadata().ok());
                if !matches!((child_meta,path_meta,root_now), (Some(c),Some(p),Some(r)) if private(&c) && private(&p) && same(&c,&p) && same(&r,&root_meta)) {
                    fail(pos, "tempfile created directory identity or mode changed");
                }
                let id = NEXT.with(|n| { let id=n.get(); n.set(id.checked_add(1).unwrap_or_else(||fail(pos,"tempfile guard counter exhausted"))); id });
                ENTRIES.with(|e| e.borrow_mut().push((id, entry)));
                return Guard { id, path: path_string, pos };
            }
            fail(pos, "tempfile directory name collisions");
        }
        pub fn path(&self) -> String { self.path.clone() }
    }
    impl Drop for Guard {
        fn drop(&mut self) {
            let entry = ENTRIES.with(|e| {
                let mut entries = e.borrow_mut();
                let i = entries.iter().position(|(id,_)| *id == self.id)?;
                Some(entries.remove(i).1)
            });
            if entry.is_some_and(|e| !e.remove()) {
                fail(self.pos, "tempfile owned empty directory cleanup refused");
            }
        }
    }
}
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
pub use linux::{Guard, cleanup_all};
#[cfg(not(all(target_os = "linux", target_arch = "x86_64")))]
pub struct Guard;
#[cfg(not(all(target_os = "linux", target_arch = "x86_64")))]
impl Guard {
    pub fn new(pos: Pos) -> Self { fail(pos, "tempfile subset requires Linux x86_64") }
    pub fn path(&self) -> String { unreachable!() }
}
#[cfg(not(all(target_os = "linux", target_arch = "x86_64")))]
pub fn cleanup_all() {}
