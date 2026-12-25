// Independent bounded ReturnLogger.info(str) subset: value identity, no log I/O.
use super::py_rt::{fail, Pos};

const MAX_BYTES: usize = 65_536;

pub fn return_text(message: &str) -> Option<&str> {
    if message.len() > MAX_BYTES { None } else { Some(message) }
}

pub fn info(message: String, pos: Pos) -> String {
    if return_text(&message).is_none() {
        fail(pos, "ValueError: outside supported structlog 65536-byte message subset");
    }
    message
}
