// Independently authored bounded ASCII identifier transformations.
// Inflection 0.6.1 is used only as a testing oracle, not as Rust source/data.
use super::py_rt::{fail, Pos};

const MAX_BYTES: usize = 4096;

fn valid_ident(word: &str, hyphen: bool) -> bool {
    let bytes = word.as_bytes();
    if bytes.is_empty() || bytes.len() > MAX_BYTES || !bytes[0].is_ascii_alphabetic() {
        return false;
    }
    let mut after_separator = false;
    for &byte in &bytes[1..] {
        if byte.is_ascii_alphanumeric() {
            after_separator = false;
        } else if (byte == b'_' || (hyphen && byte == b'-')) && !after_separator {
            after_separator = true;
        } else {
            return false;
        }
    }
    !after_separator
}

pub fn underscore_ident(word: &str) -> Option<String> {
    if !valid_ident(word, true) { return None; }
    let bytes = word.as_bytes();
    // Inserting at most one separator before any character bounds output
    // by 2*MAX_BYTES. No locale or Unicode case mappings are needed.
    let mut out = String::with_capacity(bytes.len());
    for (i, &cur) in bytes.iter().enumerate() {
        if cur == b'_' || cur == b'-' {
            out.push('_');
            continue;
        }
        if i != 0 && cur.is_ascii_uppercase() {
            let prev = bytes[i-1];
            let after_lower_or_digit = prev.is_ascii_lowercase() || prev.is_ascii_digit();
            let starts_mixed_case_word = prev.is_ascii_uppercase() &&
                bytes.get(i+1).is_some_and(|next| next.is_ascii_lowercase());
            if after_lower_or_digit || starts_mixed_case_word {
                out.push('_');
            }
        }
        out.push(cur.to_ascii_lowercase() as char);
    }
    Some(out)
}

pub fn camelize_ident(word: &str) -> Option<String> {
    if !valid_ident(word, false) { return None; }
    let mut out = String::with_capacity(word.len());
    let mut first = true;
    for c in word.bytes() {
        if c == b'_' {
            first = true;
            continue;
        }
        out.push(if first { c.to_ascii_uppercase() as char } else { c as char });
        first = false;
    }
    Some(out)
}

pub fn underscore(word: String, pos: Pos) -> String {
    underscore_ident(&word).unwrap_or_else(|| fail(pos, "ValueError: outside supported inflection underscore ASCII identifier subset"))
}
pub fn camelize(word: String, pos: Pos) -> String {
    camelize_ident(&word).unwrap_or_else(|| fail(pos, "ValueError: outside supported inflection camelize ASCII identifier subset"))
}
