// CPython 3.12 urllib.parse.quote's UTF-8 str subset, without any I/O.
#[inline(never)]
pub fn quote(text: &str, safe: &str) -> String {
    const HEX: &[u8; 16] = b"0123456789ABCDEF";
    let mut additional = [false; 128];
    for byte in safe.bytes().filter(u8::is_ascii) {
        additional[usize::from(byte)] = true;
    }
    let mut result = String::with_capacity(text.len());
    for byte in text.bytes() {
        let unreserved = byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'.' | b'_' | b'~');
        if unreserved || (byte.is_ascii() && additional[usize::from(byte)]) {
            result.push(char::from(byte));
        } else {
            result.push('%');
            result.push(char::from(HEX[usize::from(byte >> 4)]));
            result.push(char::from(HEX[usize::from(byte & 0x0F)]));
        }
    }
    result
}
