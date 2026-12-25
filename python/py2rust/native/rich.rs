// Independent bounded implementation of the plain-text Rich 15.0.0 subset.
// Reference behavior was checked on synthetic strings, including controls.
use super::py_rt::{fail, Pos};

const MAX_BYTES: usize = 4096;

pub fn plain_text(input: &str) -> Option<String> {
    if input.len() > MAX_BYTES {
        return None;
    }
    Some(input.chars().filter(|c| !matches!(c, '\u{7}' | '\u{8}' | '\u{b}' | '\u{c}' | '\u{d}')).collect())
}

pub fn plain(input: String, pos: Pos) -> String {
    plain_text(&input).unwrap_or_else(|| fail(pos, "ValueError: outside supported rich 4096-byte text subset"))
}
