// ASCII literal IPv4Address(...).compressed, CPython 3.12.16.
// The converter bounds input size and excludes Unicode and other objects.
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

fn parse_octet(octet: &str) -> Result<u8, String> {
    if octet.is_empty() {
        return Err("Empty octet not permitted".to_owned());
    }
    if !octet.bytes().all(|b| b.is_ascii_digit()) {
        return Err(format!("Only decimal digits permitted in {}", ascii_repr(octet)));
    }
    if octet.len() > 3 {
        return Err(format!("At most 3 characters permitted in {}", ascii_repr(octet)));
    }
    if octet != "0" && octet.starts_with('0') {
        return Err(format!("Leading zeros are not permitted in {}", ascii_repr(octet)));
    }
    // Length and digit checks above make this sum at most 999.
    let number = octet.bytes().fold(0u16, |n,b| n*10 + u16::from(b-b'0'));
    if number > 255 {
        return Err(format!("Octet {number} (> 255) not permitted"));
    }
    Ok(number as u8)
}

pub fn parse_compressed(input: &str) -> Result<String, String> {
    if input.contains('/') {
        return Err(format!("ipaddress.AddressValueError: Unexpected '/' in {}", ascii_repr(input)));
    }
    if input.is_empty() {
        return Err("ipaddress.AddressValueError: Address cannot be empty".to_owned());
    }
    if input.bytes().filter(|&b| b == b'.').count() != 3 {
        return Err(format!("ipaddress.AddressValueError: Expected 4 octets in {}", ascii_repr(input)));
    }
    let mut octets = [0u8; 4];
    for (i,piece) in input.split('.').enumerate() {
        octets[i] = parse_octet(piece).map_err(|why|
            format!("ipaddress.AddressValueError: {why} in {}", ascii_repr(input)))?;
    }
    Ok(format!("{}.{}.{}.{}", octets[0], octets[1], octets[2], octets[3]))
}

pub fn compressed(input: &str, pos: Pos) -> String {
    parse_compressed(input).unwrap_or_else(|message| fail(pos, &message))
}
