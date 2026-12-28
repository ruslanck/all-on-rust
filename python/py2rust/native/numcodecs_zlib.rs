// Bounded numcodecs Zlib level=1 semantic interoperability adapter.
// Stored DEFLATE blocks are valid RFC1950 streams, not zlib level=1 byte parity.
// Reuses the independently tested native RFC1950/1951 implementation.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
const MAX_RAW: usize = 65_536;
const MAX_WIRE: usize = 131_072;
type Result<T> = std::result::Result<T, &'static str>;

pub(super) fn encode_wire(raw: &[u8]) -> Result<Vec<u8>> {
    if raw.len() > MAX_RAW { return Err("uncompressed input exceeds 65536 bytes"); }
    super::py_zlib::encode(raw)
}
pub(super) fn decode_wire(wire: &[u8]) -> Result<Vec<u8>> {
    if wire.len() > MAX_WIRE { return Err("compressed input exceeds 131072 bytes"); }
    // Shared decoder independently bounds intermediate inflation to 4 MiB.
    let raw = super::py_zlib::decode(wire)?;
    if raw.len() > MAX_RAW { return Err("decoded output exceeds 65536 bytes"); }
    Ok(raw)
}
pub fn encode(raw: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(encode_wire(raw.as_slice()).unwrap_or_else(|e| fail(pos, &format!("numcodecs.Zlib.encode: {e}"))))
}
pub fn decode(wire: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(decode_wire(wire.as_slice()).unwrap_or_else(|e| fail(pos, &format!("numcodecs.Zlib.decode: {e}"))))
}
