// CPython 3.12.16 json.dumps subset, no third-party crates or runtime Python.
use std::fmt::Write as _;

pub fn null(_: ()) -> String { "null".to_owned() }
pub fn boolean(value: bool) -> String { if value { "true" } else { "false" }.to_owned() }
pub fn integer(value: i128) -> String { value.to_string() }

fn unicode_unit(out: &mut String, unit: u16) {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    out.push_str("\\u");
    for shift in [12, 8, 4, 0] {
        out.push(char::from(HEX[usize::from((unit >> shift) & 15)]));
    }
}

pub fn string(input: String, ensure_ascii: bool) -> String {
    let mut out = String::new();
    out.push('"');
    for c in input.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{0008}' => out.push_str("\\b"),
            '\u{000c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c < ' ' || (ensure_ascii && c >= '\u{007f}') => {
                // Rust strings contain Unicode scalar values. encode_utf16
                // gives the exact high/low pair for supplementary characters.
                for unit in c.encode_utf16(&mut [0u16; 2]) {
                    unicode_unit(&mut out, *unit);
                }
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

pub fn int_list(items: crate::py_rt::IntList) -> String {
    let mut out = String::from("[");
    for (i, n) in items.iter_live().enumerate() {
        if i != 0 { out.push_str(", "); }
        // Formatting an i128 as decimal into a String cannot fail.
        write!(out, "{n}").unwrap();
    }
    out.push(']');
    out
}
