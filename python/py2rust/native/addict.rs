// Bounded native projection of addict.Dict 2.4.0 inline int-valued mappings.
// The compiler resolves public literal keys, including last-value duplicate
// semantics. Every source value is still evaluated exactly once in order.
use super::py_rt::{fail, Pos};

pub fn field(values: &[i128], index: usize, pos: Pos) -> i128 {
    if values.is_empty() || values.len() > 4096 {
        fail(pos, "addict: inline mapping pair count outside subset limit 1..4096");
    }
    values.get(index).copied().unwrap_or_else(|| {
        fail(pos, "addict: missing field outside subset")
    })
}
