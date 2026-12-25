// Independent bounded FrozenList for the pure frozenlist 1.8.0 reference.
use super::py_rt::{fail, IntList, Pos};
use std::{cell::RefCell, fmt, rc::Rc};

const MAX_ITEMS: usize = 4096;

struct State {
    values: Vec<i128>,
    frozen: bool,
}

#[derive(Clone)]
pub struct FrozenList(Rc<RefCell<State>>);

impl FrozenList {
    pub fn new(values: Vec<i128>, pos: Pos) -> Self {
        if values.len() > MAX_ITEMS {
            fail(pos, "frozenlist.FrozenList: length exceeds subset limit 4096");
        }
        Self(Rc::new(RefCell::new(State { values, frozen: false })))
    }

    pub fn from_list(source: IntList, pos: Pos) -> Self {
        let len = source.len();
        if len > MAX_ITEMS as i128 {
            fail(pos, "frozenlist.FrozenList: length exceeds subset limit 4096");
        }
        Self::new((0..len).map(|i| source.at(i, pos)).collect(), pos)
    }

    pub fn frozen(&self) -> bool {
        self.0.borrow().frozen
    }

    pub fn freeze(&self) {
        self.0.borrow_mut().frozen = true;
    }

    pub fn append(&self, value: i128, pos: Pos) {
        let mut state = self.0.borrow_mut();
        if state.frozen {
            fail(pos, "RuntimeError: Cannot modify frozen list.");
        }
        if state.values.len() == MAX_ITEMS {
            fail(pos, "frozenlist.FrozenList: length exceeds subset limit 4096");
        }
        state.values.push(value);
    }

    pub fn len(&self) -> i128 {
        self.0.borrow().values.len() as i128
    }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        // CPython's list index converts to Py_ssize_t before normalization.
        if index < isize::MIN as i128 || index > isize::MAX as i128 {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let state = self.0.borrow();
        let len = state.values.len() as i128;
        let normalized = if index < 0 { len + index } else { index };
        if normalized < 0 || normalized >= len {
            fail(pos, "IndexError: list index out of range");
        }
        state.values[normalized as usize]
    }
}

impl fmt::Display for FrozenList {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        let state = self.0.borrow();
        write!(out, "<FrozenList(frozen={}, {:?})>",
            if state.frozen { "True" } else { "False" }, state.values)
    }
}
