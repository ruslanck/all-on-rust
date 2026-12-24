// Bounded more_itertools.chunked (11.2.1), default non-strict mode.
// The inline source is owned, evaluated once before iterator construction.
// Each next() allocates a fresh IntList, preserving Python list alias semantics.
use super::py_rt::{fail, IntList, Pos};

pub struct Chunked {
    values: std::vec::IntoIter<i128>,
    n: usize,
}

pub fn chunked(values: Vec<i128>, n: i128, pos: Pos) -> Chunked {
    if n < 0 {
        fail(pos, "ValueError: n must be at least 0");
    }
    if n > 4096 {
        fail(pos, "more_itertools.chunked: size exceeds subset limit 4096");
    }
    Chunked { values: values.into_iter(), n: n as usize }
}

impl Iterator for Chunked {
    type Item = IntList;
    fn next(&mut self) -> Option<Self::Item> {
        if self.n == 0 || self.values.len() == 0 {
            return None;
        }
        let values = self.values.by_ref().take(self.n).collect::<Vec<_>>();
        Some(IntList::new(values))
    }
}
