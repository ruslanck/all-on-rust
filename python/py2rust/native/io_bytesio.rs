// Read-only BytesIO subset. Buffer clones share a cursor; returned bytes are immutable.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
use std::{cell::Cell, rc::Rc};

struct State {
    data: Bytes,
    cursor: Cell<usize>,
}

#[derive(Clone)]
pub struct Buffer(Rc<State>);

impl Buffer {
    pub fn new(data: Bytes, pos: Pos) -> Self {
        if data.len() > 65_536 {
            fail(pos, "io.BytesIO supports at most 65536 initial bytes");
        }
        Self(Rc::new(State { data, cursor: Cell::new(0) }))
    }

    pub fn tell(&self) -> i128 { self.0.cursor.get() as i128 }

    pub fn read(&self, n: i128, pos: Pos) -> Bytes {
        let n = isize::try_from(n)
            .unwrap_or_else(|_| fail(pos, "OverflowError: cannot fit 'int' into an index-sized integer"));
        let start = self.0.cursor.get();
        let data = self.0.data.as_slice();
        // Reading after EOF leaves a past-EOF position intact.
        if start >= data.len() { return Bytes::from_slice(&[]); }
        let remaining = data.len() - start;
        let size = if n < 0 { remaining } else { remaining.min(n as usize) };
        let end = start + size;
        self.0.cursor.set(end);
        Bytes::from_slice(&data[start..end])
    }

    pub fn seek(&self, offset: i128, whence: i128, pos: Pos) -> i128 {
        // CPython converts both arguments before validating whence or position.
        let offset = isize::try_from(offset)
            .unwrap_or_else(|_| fail(pos, "OverflowError: Python int too large to convert to C ssize_t")) as i128;
        let whence = i32::try_from(whence)
            .unwrap_or_else(|_| fail(pos, "OverflowError: Python int too large to convert to C int"));
        let next = match whence {
            0 => {
                if offset < 0 { fail(pos, &format!("ValueError: negative seek value {}", offset)); }
                offset
            }
            1 => (self.tell() + offset).max(0),
            2 => (self.0.data.len() + offset).max(0),
            _ => fail(pos, &format!("ValueError: invalid whence ({}, should be 0, 1 or 2)", whence)),
        };
        if next > isize::MAX as i128 { fail(pos, "OverflowError: new position too large"); }
        self.0.cursor.set(next as usize);
        next
    }
}
