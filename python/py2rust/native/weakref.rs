// Compiled inside py_array: only this existing Rc-backed type is weakrefable.
// The argument to new() is consumed, so a temporary referent expires before
// the following expression. A successful get() owns a normal strong handle.
use super::UnsignedBytes;
use std::{cell::RefCell, rc::{Rc, Weak}};

#[derive(Clone)]
pub struct Ref(Weak<RefCell<Vec<u8>>>);

impl Ref {
    pub fn new(array: UnsignedBytes) -> Self {
        Self(Rc::downgrade(&array.0))
    }

    pub fn get(&self) -> Option<UnsignedBytes> {
        self.0.upgrade().map(UnsignedBytes)
    }
}

pub fn same(left: &Option<UnsignedBytes>, right: &Option<UnsignedBytes>) -> bool {
    match (left, right) {
        (None, None) => true,
        (Some(a), Some(b)) => Rc::ptr_eq(&a.0, &b.0),
        _ => false,
    }
}
