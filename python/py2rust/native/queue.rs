// Single-threaded bounded FIFO of signed i128 values. No runtime Python,
// thread synchronization, waiting, or general-purpose item types.
use std::{cell::RefCell, collections::VecDeque, rc::Rc};

#[derive(Clone)]
pub struct SimpleQueue(Rc<RefCell<VecDeque<i128>>>);

impl SimpleQueue {
    pub fn new() -> Self {
        Self(Rc::new(RefCell::new(VecDeque::new())))
    }

    pub fn put(&self, item: i128, pos: super::py_rt::Pos) {
        let mut queue = self.0.borrow_mut();
        if queue.len() == 4096 {
            super::py_rt::fail(pos, "SimpleQueue subset limit: at most 4096 pending values");
        }
        queue.push_back(item);
    }

    pub fn get_nowait(&self, pos: super::py_rt::Pos) -> i128 {
        self.0.borrow_mut().pop_front()
            .unwrap_or_else(|| super::py_rt::fail(pos, "queue.Empty"))
    }

    pub fn empty(&self) -> bool {
        self.0.borrow().is_empty()
    }
}
