// Bounded cachetools.LRUCache (8.0.5), str keys and signed i128 values.
use super::py_rt::{fail, Pos};
use std::{cell::RefCell, collections::{HashMap, VecDeque}, rc::Rc};

struct State {
    maxsize: usize,
    values: HashMap<String, i128>,
    order: VecDeque<String>,
}
#[derive(Clone)]
pub struct Cache(Rc<RefCell<State>>);
fn check_key(key: &str, pos: Pos) {
    if key.len() > 4096 { fail(pos, "cachetools.LRUCache: key exceeds subset limit 4096 UTF-8 bytes"); }
}
impl State {
    fn touch(&mut self, key: &str) {
        if let Some(i) = self.order.iter().position(|k| k == key) {
            self.order.remove(i);
        }
        self.order.push_back(key.to_owned());
    }
}
impl Cache {
    pub fn new(maxsize: i128, pos: Pos) -> Self {
        if !(0..=4096).contains(&maxsize) { fail(pos, "cachetools.LRUCache: maxsize outside subset range 0..4096"); }
        Self(Rc::new(RefCell::new(State {
            maxsize: maxsize as usize, values: HashMap::new(), order: VecDeque::new(),
        })))
    }
    pub fn maxsize(&self) -> i128 { self.0.borrow().maxsize as i128 }
    pub fn len(&self) -> i128 { self.0.borrow().values.len() as i128 }
    pub fn currsize(&self) -> i128 { self.len() }
    pub fn contains(&self, key: String, pos: Pos) -> bool {
        check_key(&key, pos);
        self.0.borrow().values.contains_key(&key)
    }
    pub fn at(&self, key: String, pos: Pos) -> i128 {
        check_key(&key, pos);
        let mut state = self.0.borrow_mut();
        let value = state.values.get(&key).copied().unwrap_or_else(|| fail(pos, "KeyError: missing LRUCache key"));
        state.touch(&key);
        value
    }
    pub fn put(&self, key: String, value: i128, pos: Pos) {
        check_key(&key, pos);
        let mut state = self.0.borrow_mut();
        if state.maxsize == 0 { fail(pos, "ValueError: value too large"); }
        if !state.values.contains_key(&key) && state.values.len() == state.maxsize {
            let victim = state.order.pop_front().expect("cache invariant");
            state.values.remove(&victim);
        }
        state.touch(&key);
        state.values.insert(key, value);
    }
    pub fn delete(&self, key: String, pos: Pos) {
        check_key(&key, pos);
        let mut state = self.0.borrow_mut();
        if state.values.remove(&key).is_none() { fail(pos, "KeyError: missing LRUCache key"); }
        let i = state.order.iter().position(|k| k == &key).expect("cache invariant");
        state.order.remove(i);
    }
    pub fn clear(&self) {
        let mut state = self.0.borrow_mut();
        state.values.clear();
        state.order.clear();
    }
}
