// Read-only process environment and cwd; no enumeration, writes or shell execution.
// Only Unicode scalar paths/values are representable by Py2Rust strings.
use super::py_rt::{fail, Pos};
use std::env;
use std::io::ErrorKind;

pub fn getcwd(pos: Pos) -> String {
    let path = env::current_dir().unwrap_or_else(|err| {
        // CPython POSIX getcwd exposes OSError subclasses with strerror text.
        // Match common Linux errors, without leaking arbitrary OS/path data.
        let message = if cfg!(target_os = "linux") {
            match err.raw_os_error() {
                Some(2) => "FileNotFoundError: [Errno 2] No such file or directory",
                Some(13) => "PermissionError: [Errno 13] Permission denied",
                Some(12) => "OSError: [Errno 12] Cannot allocate memory",
                Some(34) => "OSError: [Errno 34] Numerical result out of range",
                Some(36) => "OSError: [Errno 36] File name too long",
                _ => "os.getcwd failed outside the supported OS error subset",
            }
        } else {
            match err.kind() {
                ErrorKind::NotFound | ErrorKind::PermissionDenied => "os.getcwd failed outside the verified Linux error subset",
                _ => "os.getcwd failed outside the supported OS error subset",
            }
        };
        fail(pos, message)
    });
    path.into_os_string().into_string()
        .unwrap_or_else(|_| fail(pos, "os.getcwd requires a Unicode scalar path"))
}

pub fn getenv(key: &str, pos: Pos) -> Option<String> {
    // Conventional environment names are nonempty; an externally injected empty
    // name is outside this subset. '=' and NUL cannot be conventional names.
    // Avoid env::var invalid key behavior on any platform.
    if key.is_empty() { fail(pos, "os.getenv requires a nonempty key"); }
    if key.contains('\0') || key.contains('=') {
        return None;
    }
    match env::var(key) {
        Ok(value) => Some(value),
        Err(env::VarError::NotPresent) => None,
        Err(env::VarError::NotUnicode(_)) => fail(pos, "os.getenv requires a Unicode scalar environment value"),
    }
}

pub fn getenv_default(key: &str, default: String, pos: Pos) -> String {
    // Default is already evaluated before probing the environment, as in Python.
    getenv(key, pos).unwrap_or(default)
}
