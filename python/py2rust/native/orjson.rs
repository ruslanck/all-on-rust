// Independent bounded orjson 3.13.0 subset, default options only.
use crate::py_bytes::Bytes;
use crate::py_rt::{fail, Pos};
use std::fmt::Write as _;

pub enum Scalar {
    Null(()),
    Bool(bool),
    Int(i128),
    Str(String),
}

fn quote(out: &mut String, text: &str) {
    out.push('"');
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{0}'..='\u{1f}' => write!(out, "\\u{:04x}", c as u32).unwrap(),
            _ => out.push(c),
        }
    }
    out.push('"');
}
fn write_scalar(out: &mut String, value: Scalar, pos: Pos) {
    match value {
        Scalar::Null(()) => out.push_str("null"),
        Scalar::Bool(b) => out.push_str(if b { "true" } else { "false" }),
        Scalar::Int(n) => {
            if n < i64::MIN as i128 || n > u64::MAX as i128 {
                fail(pos, "TypeError: Integer exceeds 64-bit range");
            }
            write!(out, "{n}").unwrap();
        }
        Scalar::Str(s) => {
            if s.len() > 4096 { fail(pos, "orjson string exceeds 4096 UTF-8 bytes"); }
            quote(out, &s);
        }
    }
}
pub fn dumps(value: Scalar, pos: Pos) -> Bytes {
    let mut out = String::new();
    write_scalar(&mut out, value, pos);
    Bytes::from_vec(out.into_bytes())
}
pub fn dumps_map(pairs: Vec<(&str, Scalar)>, pos: Pos) -> Bytes {
    let mut out = String::from("{");
    for (i, (key, value)) in pairs.into_iter().enumerate() {
        if i != 0 { out.push(','); }
        quote(&mut out, key);
        out.push(':');
        write_scalar(&mut out, value, pos);
    }
    out.push('}');
    Bytes::from_vec(out.into_bytes())
}

fn trimmed(s: &str) -> &str {
    s.trim_matches(|c| matches!(c, ' ' | '\t' | '\r' | '\n'))
}
pub fn loads_null(s: &str, pos: Pos) {
    if trimmed(s) != "null" { fail(pos, "orjson internal scalar grammar mismatch"); }
}
pub fn loads_bool(s: &str, pos: Pos) -> bool {
    match trimmed(s) {
        "true" => true,
        "false" => false,
        _ => fail(pos, "orjson internal scalar grammar mismatch"),
    }
}
pub fn loads_int(s: &str, pos: Pos) -> i128 {
    let n: i128 = trimmed(s).parse().unwrap_or_else(|_| fail(pos, "orjson internal scalar grammar mismatch"));
    if n < i64::MIN as i128 || n > u64::MAX as i128 {
        fail(pos, "orjson internal scalar grammar mismatch");
    }
    n
}
fn code_unit(chars: &mut impl Iterator<Item=char>, pos: Pos) -> u32 {
    let mut n = 0;
    for _ in 0..4 {
        let c = chars.next().and_then(|c| c.to_digit(16)).unwrap_or_else(|| fail(pos, "orjson internal string grammar mismatch"));
        n = 16*n+c;
    }
    n
}
pub fn loads_str(s: &str, pos: Pos) -> String {
    let mut chars = trimmed(s).chars();
    if chars.next() != Some('"') { fail(pos, "orjson internal string grammar mismatch"); }
    let mut out = String::new();
    loop {
        match chars.next() {
            Some('"') => {
                if chars.next().is_some() { fail(pos, "orjson internal string grammar mismatch"); }
                return out;
            }
            Some('\\') => {
                let c = match chars.next() {
                    Some('"' ) => '"',
                    Some('\\') => '\\',
                    Some('/') => '/',
                    Some('b') => '\u{8}',
                    Some('f') => '\u{c}',
                    Some('n') => '\n',
                    Some('r') => '\r',
                    Some('t') => '\t',
                    Some('u') => {
                        let high = code_unit(&mut chars, pos);
                        let cp = if (0xd800..=0xdbff).contains(&high) {
                            if chars.next() != Some('\\') || chars.next() != Some('u') { fail(pos, "orjson internal string grammar mismatch"); }
                            let low = code_unit(&mut chars, pos);
                            if !(0xdc00..=0xdfff).contains(&low) { fail(pos, "orjson internal string grammar mismatch"); }
                            0x10000 + ((high - 0xd800) << 10) + low - 0xdc00
                        } else { high };
                        char::from_u32(cp).unwrap_or_else(|| fail(pos, "orjson internal string grammar mismatch"))
                    }
                    _ => fail(pos, "orjson internal string grammar mismatch"),
                };
                out.push(c);
            }
            Some(c) if c >= ' ' => out.push(c),
            _ => fail(pos, "orjson internal string grammar mismatch"),
        }
    }
}
