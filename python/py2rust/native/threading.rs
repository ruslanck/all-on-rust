// Single-threaded Event flag; deliberately no wait, notifications, or threads.
use std::{cell::Cell, rc::Rc};

#[derive(Clone)]
pub struct Event(Rc<Cell<bool>>);

impl Event {
    pub fn new() -> Self {
        Self(Rc::new(Cell::new(false)))
    }
    pub fn set(&self) {
        self.0.set(true);
    }
    pub fn clear(&self) {
        self.0.set(false);
    }
    pub fn is_set(&self) -> bool {
        self.0.get()
    }
    pub fn same(&self, other: &Self) -> bool {
        Rc::ptr_eq(&self.0, &other.0)
    }
}
