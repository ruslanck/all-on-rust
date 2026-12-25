// Limited deterministic printable-ASCII branch of chardet 7.7.0 defaults.
// This is not a general encoding detector: language inference, BOMs,
// markup, escape encodings and binary format magic are outside the subset.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

fn accepted(data: &[u8]) -> bool {
    if !(1..=4096).contains(&data.len()) { return false; }
    if !data.iter().all(|&b| matches!(b, b'\t' | b'\n' | b'\r' | 0x20..=0x7e)
            && !matches!(b, b'+' | b'~' | b'<' | b'#')) {
        return false;
    }
    // These prefixes might reach an earlier magic-number stage even though
    // all bytes are ASCII. RIFF/FORM are rejected conservatively regardless
    // of subtype. Actual UTF16/32/BOM patterns cannot fit this byte grammar.
    let magic: &[&[u8]] = &[b"GIF87a", b"GIF89a", b"8BPS", b"qoif", b"BM", b"ID3",
        b"MThd", b"OggS", b"fLaC", b"BZh", b"%PDF-", b"ARROW1", b"PAR1", b"dex\n",
        b"MZ", b"wOFF", b"wOF2", b"OTTO", b"RIFF", b"FORM"];
    if magic.iter().any(|sig| data.starts_with(sig)) { return false; }
    if data.get(257..263) == Some(b"ustar ") { return false; }
    true
}
fn validate(data: Bytes, pos: Pos) {
    if !accepted(data.as_slice()) {
        fail(pos, "ValueError: outside supported chardet plain ASCII subset");
    }
}
pub fn encoding(data: Bytes, pos: Pos) -> String {
    validate(data, pos);
    "ascii".to_owned()
}
pub fn confidence(data: Bytes, pos: Pos) -> f64 {
    validate(data, pos);
    1.0
}
pub fn mime_type(data: Bytes, pos: Pos) -> String {
    validate(data, pos);
    "text/plain".to_owned()
}
