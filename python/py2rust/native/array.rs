// The unsigned-byte array subset: clones share mutable storage, byte snapshots do not.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
use std::{cell::RefCell, ffi::c_long, rc::Rc};

#[derive(Clone)]
pub struct UnsignedBytes(Rc<RefCell<Vec<u8>>>);

impl UnsignedBytes {
    pub fn new() -> Self { Self(Rc::new(RefCell::new(Vec::new()))) }
    pub fn len(&self) -> i128 { self.0.borrow().len() as i128 }

    pub fn append(&self, n: i128, pos: Pos) {
        // CPython's B_setitem first converts the Python integer to C long,
        // then checks 0..=255. C long is 32 bits on Win64, 64 on LP64.
        let value = c_long::try_from(n)
            .unwrap_or_else(|_| fail(pos, "OverflowError: Python int too large to convert to C long"));
        let octet = u8::try_from(value).unwrap_or_else(|_| if value < 0 {
            fail(pos, "OverflowError: unsigned byte integer is less than minimum")
        } else {
            fail(pos, "OverflowError: unsigned byte integer is greater than maximum")
        });
        self.0.borrow_mut().push(octet);
    }

    pub fn tobytes(&self) -> Bytes { Bytes::from_slice(self.0.borrow().as_slice()) }
}
