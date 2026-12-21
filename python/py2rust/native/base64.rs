// RFC 4648, section 4. This is data encoding; no cryptographic operations.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const ALPHABET: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

pub(super) fn encode(data: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(data.len().div_ceil(3) * 4);
    for chunk in data.chunks(3) {
        let group = u32::from_be_bytes([0, chunk[0], *chunk.get(1).unwrap_or(&0), *chunk.get(2).unwrap_or(&0)]);
        for (i, shift) in [18, 12, 6, 0].into_iter().enumerate() {
            out.push(if i <= chunk.len() { ALPHABET[((group >> shift) & 63) as usize] } else { b'=' });
        }
    }
    out
}

fn sextet(c: u8) -> Option<u8> {
    Some(match c {
        b'A'..=b'Z' => c - b'A', b'a'..=b'z' => c - b'a' + 26,
        b'0'..=b'9' => c - b'0' + 52, b'+' => 62, b'/' => 63,
        _ => return None,
    })
}

pub(super) fn decode_strict(data: &[u8]) -> Result<Vec<u8>, String> {
    let error = |message: &str| format!("binascii.Error: {message}");
    let mut out = Vec::with_capacity(data.len() / 4 * 3);
    let mut letters = 0;
    let (mut value, mut bits) = (0_u16, 0_u32);
    for (i, &c) in data.iter().enumerate() {
        let remainder = letters % 4;
        if c == b'=' {
            if i == 0 { return Err(error("Leading padding not allowed")); }
            if remainder == 0 { return Err(error("Excess padding not allowed")); }
            let pads = i + 1 - letters;
            if remainder >= 2 && pads == 4 - remainder {
                if i + 1 != data.len() { return Err(error("Excess data after padding")); }
                return Ok(out);
            }
            continue;
        }
        let digit = sextet(c).ok_or_else(|| error("Only base64 data is allowed"))?;
        if i != letters { return Err(error("Discontinuous padding not allowed")); }
        letters += 1;
        value = (value << 6) | u16::from(digit);
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push((value >> bits) as u8);
            value &= (1 << bits) - 1;
        }
    }
    match letters % 4 {
        0 => Ok(out),
        1 => Err(error(&format!("Invalid base64-encoded string: number of data characters ({letters}) cannot be 1 more than a multiple of 4"))),
        _ => Err(error("Incorrect padding")),
    }
}

pub fn b64encode(s: Bytes) -> Bytes { Bytes::from_vec(encode(s.as_slice())) }
pub fn b64decode(s: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(decode_strict(s.as_slice()).unwrap_or_else(|message| fail(pos, &message)))
}
