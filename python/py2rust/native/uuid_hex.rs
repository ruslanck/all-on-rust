// ASCII literal UUID constructor followed by .hex, CPython 3.12.16.
// The converter bounds input size and excludes Unicode and other constructors.
use super::py_rt::{fail, Pos};

fn ascii_repr(text: &str) -> String {
    // CPython's repr uses double quotes only when doing so avoids escaping
    // a single quote without needing to escape a double quote instead.
    let quote = if text.contains('\'') && !text.contains('"') { '"' } else { '\'' };
    let mut repr = String::new();
    repr.push(quote);
    for c in text.chars() {
        match c {
            '\\' => repr.push_str("\\\\"),
            '\t' => repr.push_str("\\t"),
            '\n' => repr.push_str("\\n"),
            '\r' => repr.push_str("\\r"),
            other if other == quote => { repr.push('\\'); repr.push(other); }
            other if (' '..='~').contains(&other) => repr.push(other),
            other => repr.push_str(&format!("\\x{:02x}", other as u32)),
        }
    }
    repr.push(quote);
    repr
}

fn int16(text: &str) -> Option<u128> {
    let stripped = text.trim_matches(|c| matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c'));
    let stripped = stripped.strip_prefix('+').unwrap_or(stripped);
    let mut digits = stripped.as_bytes();
    if digits.starts_with(b"0x") || digits.starts_with(b"0X") {
        digits = &digits[2..];
        // int("0x_ff", 16) allows one underscore just after the prefix.
        if digits.first() == Some(&b'_') {
            digits = &digits[1..];
        }
    }
    let mut result = 0u128;
    let mut needs_digit = true;
    for &byte in digits {
        if byte == b'_' && !needs_digit {
            needs_digit = true;
            continue;
        }
        let d = match byte {
            b'0'..=b'9' => byte - b'0',
            b'a'..=b'f' => byte - b'a' + 10,
            b'A'..=b'F' => byte - b'A' + 10,
            _ => return None,
        };
        result = result.checked_mul(16)?.checked_add(u128::from(d))?;
        needs_digit = false;
    }
    (!needs_digit).then_some(result)
}

pub fn parse_hex(input: &str) -> Result<String, String> {
    // The following two replacements are separate passes, not a prefix test.
    let source = input.replace("urn:", "").replace("uuid:", "");
    let digits = source.trim_matches(|c| c == '{' || c == '}').replace('-', "");
    if digits.len() != 32 {
        return Err("ValueError: badly formed hexadecimal UUID string".to_owned());
    }
    match int16(&digits) {
        Some(value) => Ok(format!("{value:032x}")),
        None => Err(format!("ValueError: invalid literal for int() with base 16: {}", ascii_repr(&digits))),
    }
}

pub fn hex(input: &str, pos: Pos) -> String {
    parse_hex(input).unwrap_or_else(|message| fail(pos, &message))
}
