// jsonpickle 4.1.4 encode subset: default stdlib JSON integer-list output.
use crate::py_rt::{fail, IntList, Pos};

pub fn encode(items: IntList, pos: Pos) -> String {
    if items.len() > 4096 {
        fail(pos, "jsonpickle list exceeds 4096 elements");
    }
    crate::py_json::int_list(items)
}
