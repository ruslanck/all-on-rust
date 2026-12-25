// Independent bounded disabled tqdm 4.70.2 iteration. No terminal output,
// progress state, timer, renderer, or library code is required.
use super::py_rt::{self, fail, Pos};

const MAX_ITEMS: u128 = 4096;

fn no_overrides(pos: Pos) {
    if std::env::vars_os().any(|(key, _)| key.to_string_lossy().starts_with("TQDM_")) {
        fail(pos, "tqdm subset requires no TQDM_ environment overrides");
    }
}

pub fn display(values: Vec<i128>, pos: Pos) -> std::vec::IntoIter<i128> {
    no_overrides(pos);
    if values.len() as u128 > MAX_ITEMS { fail(pos, "tqdm subset limits iterable length to 4096"); }
    values.into_iter()
}

pub fn range_length(start: i128, stop: i128, step: i128) -> Option<u128> {
    if step == 0 { return None; }
    if (step > 0 && start >= stop) || (step < 0 && start <= stop) { return Some(0); }
    // abs_diff avoids signed overflow across the whole i128 domain. Ceiling
    // division as 1 + (distance-1)/step avoids overflow in the numerator,
    // including the largest possible distance and i128::MIN negative step.
    Some(1 + (start.abs_diff(stop) - 1) / step.unsigned_abs())
}

pub fn range(start: i128, stop: i128, step: i128, range_pos: Pos, pos: Pos) -> py_rt::Range {
    let n=range_length(start, stop, step).unwrap_or_else(|| fail(range_pos, "ValueError: range() arg 3 must not be zero"));
    no_overrides(pos);
    if n > MAX_ITEMS { fail(pos, "tqdm subset limits iterable length to 4096"); }
    py_rt::range(start, stop, step, range_pos)
}
