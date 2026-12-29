// Bounded local response model: UTF-8 body, integer status; no transport.
use crate::py_rt::{fail, Pos};

const MAX_BODY: usize = 65536;
struct Response {
    status: i128,
    body: Vec<u8>,
}
impl Response {
    fn new(text: &str, status: i128, pos: Pos) -> Self {
        if !(100..=599).contains(&status) || text.len() > MAX_BODY {
            fail(pos, "aiohttp Response: status or UTF-8 body outside bounded profile");
        }
        // Encoding UTF-8 here and decoding on projection models Response's
        // actual body without launching a server or using Python.
        Self { status, body: text.as_bytes().to_vec() }
    }
}
pub fn status(text: &str, status: i128, pos: Pos) -> i128 {
    Response::new(text, status, pos).status
}
pub fn text(text: &str, status: i128, pos: Pos) -> String {
    let body = Response::new(text, status, pos).body;
    String::from_utf8(body).unwrap_or_else(|_| fail(pos, "aiohttp Response: invalid UTF-8 body"))
}
