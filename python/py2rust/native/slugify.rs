// Independently authored bounded ASCII slug construction; python-slugify
// 9.2.1 is a test oracle only. No entity/unicode/general option processing.
use super::py_rt::{fail, Pos};

pub fn slugify(data: String, pos: Pos) -> String {
    if data.len() > 4096 {
        fail(pos, "ValueError: outside supported slugify ASCII subset");
    }
    let mut out = String::new();
    let mut need_separator = false;
    for c in data.bytes() {
        if c.is_ascii_alphanumeric() {
            if need_separator && !out.is_empty() {
                out.push('-');
            }
            need_separator = false;
            out.push(c.to_ascii_lowercase() as char);
        } else if matches!(c, b' ' | b'\t' | b'\n' | b'\r' | b'-' | b'_' | b'.' | b'/' | b'!' | b'?' | b':' | b';') {
            need_separator = true;
        } else {
            fail(pos, "ValueError: outside supported slugify ASCII subset");
        }
    }
    out
}
