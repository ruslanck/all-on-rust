// Native serialization of the documented bounded flat scalar TOML subset.
// Written from TOML syntax and differential checks against tomli-w 1.2.0.
use std::fmt::Write as _;

pub enum Scalar {
    Str(String),
    Int(i128),
    Bool(bool),
}

fn quoted(out: &mut String, text: &str) {
    out.push('"');
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push('\t'),
            '\u{0}'..='\u{1f}' | '\u{7f}' => write!(out, "\\u{:04x}", c as u32).unwrap(),
            _ => out.push(c),
        }
    }
    out.push('"');
}

pub fn dumps(pairs: Vec<(&str, Scalar)>, location: crate::py_rt::Pos) -> String {
    let mut result = String::new();
    for (key, value) in pairs {
        if let Scalar::Str(ref text) = value {
            if text.len() > 4096 {
                crate::py_rt::fail(location, "tomli_w string exceeds 4096 UTF-8 bytes");
            }
        }
        if !key.is_empty() && key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_') {
            result.push_str(key);
        } else {
            quoted(&mut result, key);
        }
        result.push_str(" = ");
        match value {
            Scalar::Str(text) => quoted(&mut result, &text),
            Scalar::Int(n) => write!(&mut result, "{n}").unwrap(),
            Scalar::Bool(b) => result.push_str(if b { "true" } else { "false" }),
        }
        result.push('\n');
    }
    result
}
