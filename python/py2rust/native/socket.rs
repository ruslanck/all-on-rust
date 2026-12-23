// Canonical full IPv4 dotted-quad conversion only; no network or system calls.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const BAD_ADDRESS: &str =
    "OSError: illegal IP address string passed to inet_aton (subset requires four canonical decimal ASCII octets)";

pub fn parse(input: &str) -> Result<[u8; 4], &'static str> {
    if input.as_bytes().contains(&0) {
        return Err("ValueError: embedded null character");
    }
    if !(7..=15).contains(&input.len()) {
        return Err(BAD_ADDRESS);
    }
    let mut parts = input.split('.');
    let mut result = [0; 4];
    for octet in &mut result {
        let s = parts.next().ok_or(BAD_ADDRESS)?;
        if s.is_empty() || s.len() > 3 || (s.len() > 1 && s.as_bytes()[0] == b'0')
            || !s.bytes().all(|c| c.is_ascii_digit()) {
            return Err(BAD_ADDRESS);
        }
        let n = s.bytes().fold(0u16, |n, c| n * 10 + u16::from(c - b'0'));
        *octet = u8::try_from(n).map_err(|_| BAD_ADDRESS)?;
    }
    if parts.next().is_some() {
        return Err(BAD_ADDRESS);
    }
    Ok(result)
}

pub fn inet_aton(input: &str, pos: Pos) -> Bytes {
    let octets = parse(input).unwrap_or_else(|message| fail(pos, message));
    Bytes::from_slice(&octets)
}

pub fn inet_ntoa(input: Bytes, pos: Pos) -> String {
    let octets: &[u8; 4] = input.as_slice().try_into()
        .unwrap_or_else(|_| fail(pos, "OSError: packed IP wrong length for inet_ntoa"));
    format!("{}.{}.{}.{}", octets[0], octets[1], octets[2], octets[3])
}
