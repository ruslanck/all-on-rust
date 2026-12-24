// Bounded recognizer for the zero-chaos, prioritized ASCII/UTF-8 paths
// of charset-normalizer 3.5.3 (default settings), not a general detector.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

fn recognize(data: &[u8]) -> Option<&'static str> {
    if data.len() > 2560 { return None; }
    let (bom, body) = match data.strip_prefix(&[0xef, 0xbb, 0xbf]) {
        Some(rest) => (true, rest), None => (false, data),
    };
    if body.is_empty() { return Some("utf_8"); }
    let s = std::str::from_utf8(body).ok()?;
    let ascii = s.is_ascii();
    if ascii {
        let lowered = s.to_ascii_lowercase();
        if lowered.contains("coding") || lowered.contains("charset") { return None; }
    }
    let mut printable=0usize;
    let mut punct=0usize;
    let mut word=0usize;
    for c in s.chars() {
        if matches!(c, ' ' | '\t' | '\r' | '\n') {
            if c==' ' { printable+=1; }
            word=0;
            continue;
        }
        if !(matches!(c, ',' | ':' | ';' | '-' | '.' | '!' | '?') ||
            (ascii && c.is_ascii_alphanumeric()) ||
            (!ascii && matches!(c, '\u{0430}'..='\u{044f}' | '\u{0451}'))) {
            return None;
        }
        word+=1;
        if !ascii && word>23 { return None; }
        printable+=1;
        if matches!(c,'.'|'!'|'?') { punct+=1; }
    }
    // The reference punctuation plugin sees printable chars only, and
    // flags ratio >= 0.3. Counting every punctuation (even repeats) is
    // conservative. Words, scripts, declaration markers and SIGs are
    // restricted above so no other plugin contributes mess in this subset.
    if printable>0 && 10*punct >= 3*printable { return None; }
    Some(if ascii && !bom { "ascii" } else { "utf_8" })
}

pub fn encoding(data: Bytes, pos: Pos) -> String {
    recognize(data.as_slice()).unwrap_or_else(||
        fail(pos,"ValueError: outside supported charset_normalizer text subset")).to_owned()
}
