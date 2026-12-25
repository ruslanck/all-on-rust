// Independent fixed INFO log-record formatting; no logger or I/O runtime.
use super::py_rt::{fail, Pos};

const MAX_BYTES: usize = 65_536;
const GREEN: &str = "\x1b[32m";
const RESET: &str = "\x1b[0m";

// Four static layouts; the optional explicit reset token is a suffix.
#[derive(Copy, Clone)]
pub enum Layout { Name, Space, Compact, Message }

pub fn format_text(name: &str, msg: &str, layout: Layout, explicit_reset: bool, color: bool) -> Option<String> {
    if msg.len() > MAX_BYTES { return None; }
    let mut out = String::new();
    if color { out.push_str(GREEN); }
    match layout {
        Layout::Name => { out.push_str("INFO:"); out.push_str(name); out.push(':'); }
        Layout::Space => out.push_str("INFO: "),
        Layout::Compact => out.push_str("INFO:"),
        Layout::Message => {},
    }
    out.push_str(msg);
    if color && (explicit_reset || !out.ends_with(RESET)) { out.push_str(RESET); }
    Some(out)
}

pub fn format(name: &str, msg: String, layout: Layout, explicit_reset: bool, force: bool, pos: Pos) -> String {
    // Presence, not truthiness, of these environment variables matters.
    let color = force || std::env::var_os("FORCE_COLOR").is_some() || std::env::var_os("NO_COLOR").is_none();
    format_text(name, &msg, layout, explicit_reset, color)
        .unwrap_or_else(|| fail(pos, "ValueError: outside supported colorlog 65536-byte message subset"))
}
