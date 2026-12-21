// Hex representation of ordinary bytes; no separators, padding, or text conversion.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const HEX: &[u8; 16] = b"0123456789abcdef";

pub fn hexlify(src: Bytes) -> Bytes {
    let encoded = src.as_slice().iter().flat_map(|&b| {
        [HEX[usize::from(b >> 4)], HEX[usize::from(b & 0x0f)]]
    }).collect();
    Bytes::from_vec(encoded)
}

fn nibble(c: u8) -> Result<u8, &'static str> {
    match c {
        b'0'..=b'9' => Ok(c - b'0'),
        b'a'..=b'f' => Ok(c - b'a' + 10),
        b'A'..=b'F' => Ok(c - b'A' + 10),
        _ => Err("binascii.Error: Non-hexadecimal digit found"),
    }
}

pub(super) fn decode(src: &[u8]) -> Result<Vec<u8>, &'static str> {
    // Match CPython: odd length wins even when the first byte is already invalid.
    if src.len() % 2 != 0 { return Err("binascii.Error: Odd-length string"); }
    src.chunks_exact(2)
        .map(|pair| Ok((nibble(pair[0])? << 4) | nibble(pair[1])?))
        .collect()
}

pub fn unhexlify(src: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(decode(src.as_slice()).unwrap_or_else(|message| fail(pos, message)))
}
