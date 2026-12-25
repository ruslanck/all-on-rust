// Bounded pyrsistent.pvector integer-only value semantics (0.20.0 pure Python reference).
// Immutable shared handles; append copies the bounded vector, not a radix-tree implementation.
use super::py_rt::{fail, Pos};
use std::{fmt, rc::Rc};

const MAX_LEN: usize = 4096;

#[derive(Clone)]
pub struct PVector(Rc<Vec<i128>>);

impl PVector {
    pub fn new(values: Vec<i128>, pos: Pos) -> Self {
        if values.len() > MAX_LEN {
            fail(pos, "pyrsistent.pvector: length exceeds subset limit 4096");
        }
        Self(Rc::new(values))
    }

    pub fn append(&self, value: i128, pos: Pos) -> Self {
        if self.0.len() == MAX_LEN {
            fail(pos, "pyrsistent.pvector: length exceeds subset limit 4096");
        }
        let mut next = (*self.0).clone();
        next.push(value);
        Self(Rc::new(next))
    }

    pub fn len(&self) -> i128 {
        self.0.len() as i128
    }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        let size = self.len();
        let normalized = if index < 0 { index + size } else { index };
        if normalized < 0 || normalized >= size {
            fail(pos, &format!("IndexError: Index out of range: {}", normalized));
        }
        self.0[normalized as usize]
    }
}

impl fmt::Display for PVector {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "pvector({:?})", *self.0)
    }
}
