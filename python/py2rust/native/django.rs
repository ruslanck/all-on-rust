// Bounded native ASCII django.utils.text.slugify(..., allow_unicode=False).
use super::py_rt::{fail, Pos};

pub fn slugify(text: &str, pos: Pos) -> String {
    if text.len() > 65536 || !text.is_ascii() {
        fail(pos, "django slugify: expected 0..65536 ASCII bytes");
    }
    let mut out = String::with_capacity(text.len());
    let mut pending_separator = false;
    for b in text.bytes() {
        if b.is_ascii_alphanumeric() || b == b'_' {
            if pending_separator {
                out.push('-');
                pending_separator = false;
            }
            out.push(b.to_ascii_lowercase() as char);
        } else if b == b'-' || matches!(b, b'\t'..=b'\r' | 0x1c..=0x20) {
            // Python regex \s includes ASCII separators 0x1c..0x1f.
            pending_separator = true;
        }
        // Every other ASCII character is removed, not replaced.
    }
    out.trim_matches(|c| c == '-' || c == '_').to_owned()
}
