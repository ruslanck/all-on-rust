// Compact JSON adapter for a verified msgspec 0.23.0 scalar/list subset.
// The shared JSON quoting implementation matches the pinned reference.
use crate::py_bytes::Bytes;
use crate::py_rt::{fail, IntList, Pos};
use std::fmt::Write as _;

pub fn encode_null(value: ()) -> Bytes {
    Bytes::from_vec(crate::py_json::null(value).into_bytes())
}
pub fn encode_bool(value: bool) -> Bytes {
    Bytes::from_vec(crate::py_json::boolean(value).into_bytes())
}
pub fn encode_int(value: i128) -> Bytes {
    Bytes::from_vec(crate::py_json::integer(value).into_bytes())
}
pub fn encode_str(value: String, pos: Pos) -> Bytes {
    if value.len() > 4096 { fail(pos, "msgspec string exceeds 4096 UTF-8 bytes"); }
    Bytes::from_vec(crate::py_json::string(value, false).into_bytes())
}
pub fn encode_int_list(value: IntList, pos: Pos) -> Bytes {
    if value.len() > 4096 { fail(pos, "msgspec list exceeds 4096 elements"); }
    let mut out = String::from("[");
    for (i, n) in value.iter_live().enumerate() {
        if i != 0 { out.push(','); }
        write!(&mut out, "{n}").unwrap();
    }
    out.push(']');
    Bytes::from_vec(out.into_bytes())
}
