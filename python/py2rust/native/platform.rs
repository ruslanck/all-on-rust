// Name of the generated Rust executable's target OS, not the Python host.
// No environment reads, system probes, commands, or hostname collection.
use super::py_rt::{fail, Pos};

pub fn os_name(os: &str) -> Option<&'static str> {
    match os {
        "linux" => Some("Linux"),
        "windows" => Some("Windows"),
        "macos" => Some("Darwin"),
        _ => None,
    }
}

pub fn system(pos: Pos) -> String {
    os_name(std::env::consts::OS)
        .unwrap_or_else(|| fail(pos, "platform.system: unsupported Rust target OS"))
        .to_owned()
}
