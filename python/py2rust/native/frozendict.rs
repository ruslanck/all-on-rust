// Bounded native frozendict 2.5.1, read-only str -> signed i128 mappings.
use super::py_rt::{fail, Pos};
use std::collections::HashMap;
use std::rc::Rc;

#[derive(Clone)]
pub struct FrozenDict(Rc<HashMap<String, i128>>);

impl FrozenDict {
    pub fn new(items: Vec<(String, i128)>, pos: Pos) -> Self {
        if items.len() > 4096 {
            fail(pos, "frozendict: input pair count exceeds subset limit 4096");
        }
        let mut map = HashMap::with_capacity(items.len());
        for (key, value) in items {
            Self::check_key(&key, pos);
            map.insert(key, value);
        }
        Self(Rc::new(map))
    }
    pub fn new_literals(items: &[(&str, i128)], pos: Pos) -> Self {
        Self::new(items.iter().map(|(key, value)| ((*key).to_owned(), *value)).collect(), pos)
    }
    fn check_key(key: &str, pos: Pos) {
        if key.len() > 4096 {
            fail(pos, "frozendict: key exceeds subset limit 4096 UTF-8 bytes");
        }
    }
    pub fn get(&self, key: String, default: i128, pos: Pos) -> i128 {
        Self::check_key(&key, pos);
        self.0.get(&key).copied().unwrap_or(default)
    }
    pub fn len(&self) -> i128 {
        self.0.len() as i128
    }
    pub fn at(&self, key: String, pos: Pos) -> i128 {
        Self::check_key(&key, pos);
        self.0.get(&key).copied().unwrap_or_else(|| {
            fail(pos, "KeyError: missing frozendict key")
        })
    }
}
