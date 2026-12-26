// Independently implemented bounded MessagePack scalar codec; reference
// msgpack 1.2.4 used only in differential tests.
use crate::py_bytes::Bytes;
use crate::py_rt::{fail, Pos};

pub fn pack_int(n: i128, _bin: bool, pos: Pos) -> Bytes {
    let mut out = Vec::new();
    if n < i64::MIN as i128 || n > u64::MAX as i128 {
        fail(pos, "msgpack integer outside [-2^63, 2^64-1]");
    }
    if (-32..=127).contains(&n) {
        out.push(n as u8);
    } else if n < -32 {
        if let Ok(v) = i8::try_from(n) {
            out.extend([0xd0, v as u8]);
        } else if let Ok(v) = i16::try_from(n) {
            out.push(0xd1); out.extend(v.to_be_bytes());
        } else if let Ok(v) = i32::try_from(n) {
            out.push(0xd2); out.extend(v.to_be_bytes());
        } else {
            out.push(0xd3); out.extend((n as i64).to_be_bytes());
        }
    } else if let Ok(v) = u8::try_from(n) {
        out.extend([0xcc, v]);
    } else if let Ok(v) = u16::try_from(n) {
        out.push(0xcd); out.extend(v.to_be_bytes());
    } else if let Ok(v) = u32::try_from(n) {
        out.push(0xce); out.extend(v.to_be_bytes());
    } else {
        out.push(0xcf); out.extend((n as u64).to_be_bytes());
    }
    Bytes::from_vec(out)
}
fn pack_payload(data: &[u8], bin: bool, modern: bool, pos: Pos) -> Bytes {
    let n = data.len();
    if n > 4096 { fail(pos, "msgpack payload exceeds 4096 bytes"); }
    let mut out = Vec::with_capacity(n + 5);
    if bin {
        if n <= 255 { out.extend([0xc4, n as u8]); }
        else { out.push(0xc5); out.extend((n as u16).to_be_bytes()); }
    } else if n <= 31 {
        out.push(0xa0 | n as u8);
    } else if modern && n <= 255 {
        out.extend([0xd9, n as u8]);
    } else {
        out.push(0xda); out.extend((n as u16).to_be_bytes());
    }
    out.extend(data);
    Bytes::from_vec(out)
}
pub fn pack_str(s: String, bin: bool, pos: Pos) -> Bytes {
    pack_payload(s.as_bytes(), false, bin, pos)
}
pub fn pack_bytes(s: Bytes, bin: bool, pos: Pos) -> Bytes {
    pack_payload(s.as_slice(), bin, bin, pos)
}

fn payload(data: &[u8], pos: Pos) -> &[u8] {
    let Some(&tag) = data.first() else { fail(pos, "invalid msgpack scalar"); };
    let (header, n) = match tag {
        0xa0..=0xbf => (1, usize::from(tag & 31)),
        0xc4 | 0xd9 if data.len() >= 2 => (2, usize::from(data[1])),
        0xc5 | 0xda if data.len() >= 3 => (3, u16::from_be_bytes(data[1..3].try_into().unwrap()) as usize),
        0xc6 | 0xdb if data.len() >= 5 => (5, u32::from_be_bytes(data[1..5].try_into().unwrap()) as usize),
        _ => fail(pos, "invalid msgpack payload header"),
    };
    if n > 4096 || header + n != data.len() {
        fail(pos, "invalid msgpack payload length");
    }
    &data[header..]
}
pub fn unpack_bytes(data: Bytes, pos: Pos) -> Bytes {
    Bytes::from_slice(payload(data.as_slice(), pos))
}
pub fn unpack_str(data: Bytes, pos: Pos) -> String {
    match std::str::from_utf8(payload(data.as_slice(), pos)) {
        Ok(v) => v.to_owned(),
        Err(_) => fail(pos, "msgpack string is not UTF-8"),
    }
}
pub fn unpack_int(data: Bytes, pos: Pos) -> i128 {
    let raw = data.as_slice();
    match raw {
        [n @ 0..=127] => *n as i128,
        [n @ 0xe0..=0xff] => (*n as i8) as i128,
        [0xcc, n] => *n as i128,
        [0xcd, a, b] => u16::from_be_bytes([*a, *b]) as i128,
        [0xce, a, b, c, d] => u32::from_be_bytes([*a, *b, *c, *d]) as i128,
        [0xcf, rest @ ..] if rest.len() == 8 => u64::from_be_bytes(rest.try_into().unwrap()) as i128,
        [0xd0, n] => (*n as i8) as i128,
        [0xd1, a, b] => i16::from_be_bytes([*a, *b]) as i128,
        [0xd2, a, b, c, d] => i32::from_be_bytes([*a, *b, *c, *d]) as i128,
        [0xd3, rest @ ..] if rest.len() == 8 => i64::from_be_bytes(rest.try_into().unwrap()) as i128,
        _ => fail(pos, "invalid msgpack integer"),
    }
}
