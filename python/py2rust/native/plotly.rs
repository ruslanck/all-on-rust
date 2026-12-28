// Native bounded projection of Plotly 7.3.0 Scatter JSON properties.
use super::py_rt::{fail, IntList, Pos};
fn check(first: &[i128], second: &[i128], pos: Pos) {
    if first.len() > 4096 || second.len() > 4096 {
        fail(pos, "plotly: axis length outside bounded subset");
    }
}
pub fn axis(first: &[i128], second: &[i128], take_first: bool, pos: Pos) -> IntList {
    check(first, second, pos);
    IntList::new(if take_first { first } else { second }.to_vec())
}
pub fn trace_type(first: &[i128], second: &[i128], pos: Pos) -> String {
    check(first, second, pos);
    "scatter".to_owned()
}
