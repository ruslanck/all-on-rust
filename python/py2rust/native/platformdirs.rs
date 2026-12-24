// Read-only Linux XDG cache path policy for platformdirs 4.16.0.
// This is a deliberately bounded subset, with no passwd fallback, directory
// creation, normalization, filesystem inspection, or non-Linux behavior.
use super::py_rt::{fail, Pos};

fn contains_ascii_control(value: &str) -> bool {
    value.bytes().any(|b| b.is_ascii_control())
}

fn absolute_environment_path(value: &str) -> bool {
    value.starts_with('/') && value.len() <= 4096 && !contains_ascii_control(value)
}

pub fn user_cache_dir(appname: &str, pos: Pos) -> String {
    if std::env::consts::OS != "linux" {
        fail(pos, "platformdirs.user_cache_dir: unsupported Rust target OS (Linux only)");
    }
    if appname.is_empty() || appname.len() > 255 || appname == "." || appname == ".."
        || appname.contains('/') || appname.contains('\\') || contains_ascii_control(appname) {
        fail(pos, "platformdirs.user_cache_dir: appname must be one safe Unicode component of 1..255 UTF-8 bytes");
    }
    let home = std::env::var("HOME").unwrap_or_else(|_| {
        fail(pos, "platformdirs.user_cache_dir: HOME must be explicitly set to a Unicode absolute path")
    });
    if !absolute_environment_path(&home) {
        fail(pos, "platformdirs.user_cache_dir: HOME must be an absolute path of at most 4096 UTF-8 bytes without ASCII controls");
    }
    let xdg = match std::env::var("XDG_CACHE_HOME") {
        Ok(value) => value,
        Err(std::env::VarError::NotPresent) => String::new(),
        Err(std::env::VarError::NotUnicode(_)) => {
            fail(pos, "platformdirs.user_cache_dir: XDG_CACHE_HOME must be Unicode")
        }
    };
    let mut base = if xdg.is_empty() {
        format!("{}/.cache", home.trim_end_matches('/'))
    } else {
        if !absolute_environment_path(&xdg) {
            fail(pos, "platformdirs.user_cache_dir: XDG_CACHE_HOME must be empty or an absolute path of at most 4096 UTF-8 bytes without ASCII controls");
        }
        xdg
    };
    // Match lexical POSIX join: a slash-terminated base needs no extra slash.
    if !base.ends_with('/') {
        base.push('/');
    }
    base.push_str(appname);
    base
}
