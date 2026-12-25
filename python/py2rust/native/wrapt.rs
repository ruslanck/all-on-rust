// Independently implemented immediate ObjectProxy(value).__wrapped__ subset.
// The proxy does not escape; move the supported value, preserving IntList alias storage.
use super::py_rt::{fail, IntList, Pos};

pub fn scalar<T>(value: T) -> T { value }

pub fn text(value: String, pos: Pos) -> String {
    if value.len() > 65_536 {
        fail(pos, "ValueError: outside supported wrapt 65536-byte string subset");
    }
    value
}

pub fn int_list(value: IntList, pos: Pos) -> IntList {
    if value.len() > 4096 {
        fail(pos, "ValueError: outside supported wrapt 4096-item list subset");
    }
    value
}
