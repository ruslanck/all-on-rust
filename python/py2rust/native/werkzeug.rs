// Bounded local Werkzeug MultiDict.getlist, independent native implementation.
use super::py_rt::{fail, IntList, Pos};

pub fn getlist(items: &[(&str, i128)], key: &str, pos: Pos) -> IntList {
    if items.len() > 4096 {
        fail(pos, "werkzeug: MultiDict input exceeds 4096 pairs");
    }
    if key.len() > 256 || items.iter().any(|(k, _)| k.len() > 256) {
        fail(pos, "werkzeug: MultiDict key exceeds 256 UTF-8 bytes");
    }
    // Preserve duplicate occurrences in input order. Each call creates an independent list.
    IntList::new(items.iter().filter(|(k, _)| *k == key).map(|(_, v)| *v).collect())
}
