// Included inside py_click only for active Loguru use, preserving prior Click source.
impl Stream {
    pub(super) fn append_raw_loguru(&self, text: &str, pos: Pos) {
        let mut buf = self.0.borrow_mut();
        if text.len() > MAX_BYTES || buf.len() + text.len() > MAX_BYTES {
            fail(pos, "ValueError: outside supported loguru 65536-byte stream capacity");
        }
        buf.push_str(text);
    }
}
