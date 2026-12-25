// Independent bounded in-memory text stream and ECMA-48 CSI removal.
// This models only explicit Click 8.5.1 echo(..., file=StringIO, nl=True).
use super::py_rt::{fail, Pos};
use std::{cell::RefCell, rc::Rc};

const MAX_BYTES: usize = 65_536;

#[derive(Clone)]
pub struct Stream(Rc<RefCell<String>>);

impl Stream {
    pub fn new() -> Self { Self(Rc::new(RefCell::new(String::new()))) }
    pub fn getvalue(&self) -> String { self.0.borrow().clone() }
}

// A complete seven-bit CSI sequence consists of ESC[, zero or more
// parameter bytes, zero or more intermediate bytes, then one final byte.
// Scan byte ranges, but slice only at ASCII boundaries, preserving all
// valid UTF-8 and leaving non-CSI/incomplete sequences intact.
pub fn echo_text(input: &str) -> Option<String> {
    if input.len() > MAX_BYTES { return None; }
    let b = input.as_bytes();
    let mut out = String::with_capacity(input.len() + 1);
    let mut i = 0;
    let mut kept = 0;
    while i + 1 < b.len() {
        if b[i] == 0x1b && b[i + 1] == b'[' {
            let mut j = i + 2;
            while j < b.len() && (0x30..=0x3f).contains(&b[j]) { j += 1; }
            while j < b.len() && (0x20..=0x2f).contains(&b[j]) { j += 1; }
            if j < b.len() && (0x40..=0x7e).contains(&b[j]) {
                out.push_str(&input[kept..i]);
                i = j + 1;
                kept = i;
                continue;
            }
        }
        i += 1;
    }
    out.push_str(&input[kept..]);
    out.push('\n');
    if out.len() > MAX_BYTES { return None; }
    Some(out)
}

pub fn echo(input: String, stream: Stream, pos: Pos) {
    let text = echo_text(&input).unwrap_or_else(|| fail(pos, "ValueError: outside supported click 65536-byte text/output subset"));
    let mut buf = stream.0.borrow_mut();
    if buf.len() + text.len() > MAX_BYTES {
        fail(pos, "ValueError: outside supported click 65536-byte stream capacity");
    }
    buf.push_str(&text);
    // StringIO flush is a no-op on its open in-memory state.
}
