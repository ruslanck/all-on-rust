// Bounded sortedcontainers.SortedList (2.4.0), signed i128 integer elements.
use super::py_rt::{fail, Pos};
use std::{cell::RefCell, fmt, rc::Rc};

const MAX_LEN: usize = 4096;
#[derive(Clone)]
pub struct SortedList(Rc<RefCell<Vec<i128>>>);

impl SortedList {
    pub fn new(mut values: Vec<i128>, pos: Pos) -> Self {
        if values.len() > MAX_LEN {
            fail(pos, "sortedcontainers.SortedList: length exceeds subset limit 4096");
        }
        values.sort_unstable();
        Self(Rc::new(RefCell::new(values)))
    }

    pub fn add(&self, value: i128, pos: Pos) {
        let mut values = self.0.borrow_mut();
        if values.len() == MAX_LEN {
            fail(pos, "sortedcontainers.SortedList: length exceeds subset limit 4096");
        }
        // Insert after equal values, like SortedList.add. Equal integers have
        // identical values; integer identity is outside the subset.
        let index = values.partition_point(|v| *v <= value);
        values.insert(index, value);
    }

    pub fn bisect_left(&self, value: i128) -> i128 {
        self.0.borrow().partition_point(|v| *v < value) as i128
    }

    pub fn len(&self) -> i128 {
        self.0.borrow().len() as i128
    }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        let values = self.0.borrow();
        let size = values.len() as i128;
        let normalized = if index < 0 { index + size } else { index };
        if normalized < 0 || normalized >= size {
            fail(pos, "IndexError: list index out of range");
        }
        values[normalized as usize]
    }
}

impl fmt::Display for SortedList {
    fn fmt(&self, fmt: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(fmt, "SortedList({:?})", *self.0.borrow())
    }
}
