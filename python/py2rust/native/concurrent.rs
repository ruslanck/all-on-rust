// Single-threaded completed-result cell. No executors, waiting, synchronization or tasks.
use std::{cell::Cell, rc::Rc};

#[derive(Clone)]
pub struct Future(Rc<Cell<Option<i128>>>);

impl Future {
    pub fn new() -> Self {
        Self(Rc::new(Cell::new(None)))
    }
    pub fn set_result(&self, value: i128, pos: super::py_rt::Pos) {
        if self.0.get().is_some() {
            super::py_rt::fail(pos, "concurrent.futures.InvalidStateError: FINISHED");
        }
        self.0.set(Some(value));
    }
    pub fn result(&self, pos: super::py_rt::Pos) -> i128 {
        self.0.get().unwrap_or_else(|| super::py_rt::fail(
            pos, "Future.result() requires completed Future; waiting is unsupported"))
    }
    pub fn same(&self, other: &Self) -> bool {
        Rc::ptr_eq(&self.0, &other.0)
    }
}
