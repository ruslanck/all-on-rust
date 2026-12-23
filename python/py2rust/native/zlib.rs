// RFC 1950 zlib envelope over a bounded RFC 1951 DEFLATE decoder.
// Compression emits deterministic stored blocks: interoperable, not size-reducing.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const MAX_INPUT: usize = 4_194_304;
const MAX_WIRE: usize = 4_198_400;
type Result<T> = std::result::Result<T, &'static str>;

fn adler32(data: &[u8]) -> u32 {
    const MOD: u32 = 65_521;
    let (mut a, mut b) = (1u32, 0u32);
    for chunk in data.chunks(5552) {
        for &x in chunk {
            a += u32::from(x);
            b += a;
        }
        a %= MOD;
        b %= MOD;
    }
    (b << 16) | a
}

pub(super) fn encode(data: &[u8]) -> Result<Vec<u8>> {
    if data.len() > MAX_INPUT { return Err("uncompressed input exceeds 4194304 bytes"); }
    let blocks = data.len().div_ceil(65_535).max(1);
    let mut wire = Vec::with_capacity(data.len() + blocks * 5 + 6);
    // DEFLATE, 32 KiB window, no dictionary, fastest-level hint, FCHECK.
    wire.extend_from_slice(&[0x78, 0x01]);
    if data.is_empty() {
        wire.extend_from_slice(&[1, 0, 0, 255, 255]);
    } else {
        for (i, chunk) in data.chunks(65_535).enumerate() {
            wire.push(u8::from(i + 1 == blocks));
            let len = chunk.len() as u16;
            wire.extend_from_slice(&len.to_le_bytes());
            wire.extend_from_slice(&(!len).to_le_bytes());
            wire.extend_from_slice(chunk);
        }
    }
    wire.extend_from_slice(&adler32(data).to_be_bytes());
    debug_assert!(wire.len() <= MAX_WIRE);
    Ok(wire)
}

pub(super) fn decode(wire: &[u8]) -> Result<Vec<u8>> {
    if wire.len() > MAX_WIRE { return Err("compressed input exceeds 4198400 bytes"); }
    if wire.len() < 6 { return Err("truncated zlib stream"); }
    let (cmf, flg) = (wire[0], wire[1]);
    if cmf & 15 != 8 { return Err("unsupported zlib compression method"); }
    if cmf >> 4 != 7 { return Err("zlib requires default 32 KiB window"); }
    if u16::from_be_bytes([cmf, flg]) % 31 != 0 { return Err("invalid zlib FCHECK"); }
    if flg & 32 != 0 { return Err("zlib preset dictionary is unsupported"); }
    let trailer = wire.len() - 4;
    let output = super::py_gzip::inflate_zlib(&wire[2..trailer])?;
    if u32::from_be_bytes(wire[trailer..].try_into().unwrap()) != adler32(&output) {
        return Err("zlib Adler32 mismatch");
    }
    Ok(output)
}

pub fn compress(data: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(encode(data.as_slice()).unwrap_or_else(|e| fail(pos, &format!("zlib.compress: {e}"))))
}
pub fn decompress(data: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(decode(data.as_slice()).unwrap_or_else(|e| fail(pos, &format!("zlib.decompress: {e}"))))
}
