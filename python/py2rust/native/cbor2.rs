// Independently implemented bounded CBOR primitive subset. Both default and
// canonical cbor2 encoding use the same shortest definite form here. No tags,
// shared references, indefinite items, compound objects, floats or hooks.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const MIN: i128 = -(1i128 << 64);
const MAX: i128 = (1i128 << 64) - 1;
const PAYLOAD_CAP: usize = 4096;

fn head(major: u8, value: u64, out: &mut Vec<u8>) {
    let code = major << 5;
    match value {
        0..=23 => out.push(code | value as u8),
        24..=255 => { out.push(code | 24); out.push(value as u8); }
        256..=65535 => { out.push(code | 25); out.extend_from_slice(&(value as u16).to_be_bytes()); }
        65536..=4294967295 => { out.push(code | 26); out.extend_from_slice(&(value as u32).to_be_bytes()); }
        _ => { out.push(code | 27); out.extend_from_slice(&value.to_be_bytes()); }
    }
}

pub fn dump_int(value: i128, _canonical: bool, pos: Pos) -> Bytes {
    if !(MIN..=MAX).contains(&value) {
        fail(pos, "cbor2 integer outside supported primitive domain [-2^64,2^64-1]");
    }
    let mut out = Vec::with_capacity(9);
    if value >= 0 { head(0, value as u64, &mut out); }
    else { head(1, (-1 - value) as u64, &mut out); }
    Bytes::from_vec(out)
}

pub fn dump_bool(value: bool, _canonical: bool, _pos: Pos) -> Bytes {
    Bytes::from_slice(&[if value { 0xf5 } else { 0xf4 }])
}
pub fn dump_none(_: (), _canonical: bool, _pos: Pos) -> Bytes {
    Bytes::from_slice(&[0xf6])
}

fn string_like(major: u8, value: &[u8], pos: Pos) -> Bytes {
    if value.len() > PAYLOAD_CAP { fail(pos, "cbor2 scalar payload exceeds 4096 bytes"); }
    let mut out = Vec::with_capacity(value.len() + 3);
    head(major, value.len() as u64, &mut out);
    out.extend_from_slice(value);
    Bytes::from_vec(out)
}

pub fn dump_text(value: String, _canonical: bool, pos: Pos) -> Bytes {
    string_like(3, value.as_bytes(), pos)
}
pub fn dump_bytes(value: Bytes, _canonical: bool, pos: Pos) -> Bytes {
    string_like(2, value.as_slice(), pos)
}

enum Scalar {
    Integer(i128),
    Boolean(bool),
    Null,
    Text(String),
    Binary(Bytes),
}

// Read the shortest unsigned argument. Check the length before slicing and
// reject reserved, indefinite and non-minimal additional-information values.
fn argument(ai: u8, rest: &[u8]) -> Option<(u64, &[u8])> {
    let (width, minimum) = match ai {
        0..=23 => return Some((u64::from(ai), rest)),
        24 => (1, 24),
        25 => (2, 256),
        26 => (4, 65536),
        27 => (8, 4294967296),
        _ => return None,
    };
    if rest.len() < width { return None; }
    let (raw, tail) = rest.split_at(width);
    let mut value = 0u64;
    for &byte in raw { value = (value << 8) | u64::from(byte); }
    (value >= minimum).then_some((value, tail))
}

fn decode(data: &[u8]) -> Option<Scalar> {
    if data.len() > PAYLOAD_CAP + 9 { return None; }
    let (&initial, rest) = data.split_first()?;
    if initial >> 5 == 7 {
        if !rest.is_empty() { return None; }
        return match initial {
            0xf4 => Some(Scalar::Boolean(false)),
            0xf5 => Some(Scalar::Boolean(true)),
            0xf6 => Some(Scalar::Null),
            _ => None,
        };
    }
    let major = initial >> 5;
    if major > 3 { return None; }
    let (value, tail) = argument(initial & 31, rest)?;
    match major {
        0 if tail.is_empty() => Some(Scalar::Integer(i128::from(value))),
        1 if tail.is_empty() => Some(Scalar::Integer(-1 - i128::from(value))),
        2 | 3 if value <= PAYLOAD_CAP as u64 && tail.len() == value as usize => {
            if major == 2 { Some(Scalar::Binary(Bytes::from_slice(tail))) }
            else { Some(Scalar::Text(std::str::from_utf8(tail).ok()?.to_owned())) }
        }
        _ => None,
    }
}

fn checked(data: &[u8], pos: Pos) -> Scalar {
    decode(data).unwrap_or_else(|| fail(pos, "cbor2 input outside checked shortest primitive grammar"))
}
pub fn load_int(data: &[u8], pos: Pos) -> i128 {
    match checked(data, pos) { Scalar::Integer(v) => v, _ => unreachable!("checked CBOR integer") }
}
pub fn load_bool(data: &[u8], pos: Pos) -> bool {
    match checked(data, pos) { Scalar::Boolean(v) => v, _ => unreachable!("checked CBOR bool") }
}
pub fn load_none(data: &[u8], pos: Pos) {
    match checked(data, pos) { Scalar::Null => (), _ => unreachable!("checked CBOR null") }
}
pub fn load_text(data: &[u8], pos: Pos) -> String {
    match checked(data, pos) { Scalar::Text(v) => v, _ => unreachable!("checked CBOR text") }
}
pub fn load_bytes(data: &[u8], pos: Pos) -> Bytes {
    match checked(data, pos) { Scalar::Binary(v) => v, _ => unreachable!("checked CBOR bytes") }
}
