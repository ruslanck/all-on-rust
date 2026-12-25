// Independent implementation of the forced-red ANSI SGR string wrapper.
// termcolor 3.4.0 is a reference-only behavioral oracle.
use super::py_rt::{fail, Pos};

const MAX_BYTES: usize = 4096;

pub fn red_text(text: &str) -> Option<String> {
    if text.len() > MAX_BYTES {
        return None;
    }
    let mut out = String::with_capacity(text.len() + 9);
    out.push_str("\x1b[31m");
    out.push_str(text);
    out.push_str("\x1b[0m");
    Some(out)
}

pub fn red(text: String, pos: Pos) -> String {
    red_text(&text).unwrap_or_else(|| fail(pos, "ValueError: outside supported termcolor 4096-byte text subset"))
}
