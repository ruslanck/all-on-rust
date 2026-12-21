// CPython 3.12's explicit UTF-8/strict text decoder, using Rust's checked
// UTF-8 validation. Offsets in UnicodeDecodeError refer to input *bytes*.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

pub(super) fn decode_strict(src: &[u8]) -> Result<&str, String> {
    std::str::from_utf8(src).map_err(|error| {
        let start = error.valid_up_to();
        let lead = src[start];
        let (end, reason) = match error.error_len() {
            None => (src.len(), "unexpected end of data"),
            Some(n) => (start + n, if (0xc2..=0xf4).contains(&lead) {
                "invalid continuation byte"
            } else {
                "invalid start byte"
            }),
        };
        let details = if end == start + 1 {
            format!("byte 0x{lead:02x} in position {start}")
        } else {
            // Python's message uses inclusive endpoints, unlike the .end field.
            format!("bytes in position {start}-{}", end - 1)
        };
        format!("UnicodeDecodeError: 'utf-8' codec can't decode {details}: {reason}")
    })
}

pub fn decode(src: Bytes, pos: Pos) -> String {
    match decode_strict(src.as_slice()) {
        Ok(text) => text.to_owned(),
        // codecs.decode adds this exception note (bytes.decode does not).
        Err(message) => fail(pos, &format!("{message}\ndecoding with 'utf-8' codec failed")),
    }
}
