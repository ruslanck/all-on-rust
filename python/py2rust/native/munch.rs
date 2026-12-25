// Bounded native projection of Munch 4.0.0 inline integer mappings.
// Evaluate the values first, then select the last matching literal key.
use super::py_rt::{fail, Pos};

pub fn field(values: &[i128], index: Option<usize>, name: &str, pos: Pos) -> i128 {
    if values.len() > 4096 {
        fail(pos, "munch: inline mapping pair count exceeds subset limit 4096");
    }
    index.and_then(|i| values.get(i)).copied().unwrap_or_else(|| {
        fail(pos, &format!("AttributeError: {}", name))
    })
}
