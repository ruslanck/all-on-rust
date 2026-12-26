// Bounded native rpds-py 2026.9.1 HashTrieMap str -> signed i128.
// Independent snapshots implement the checked semantics, not an actual trie.
use super::py_rt::{fail, Pos};
use std::collections::HashMap;
use std::rc::Rc;

#[derive(Clone)]
pub struct HashTrieMap(Rc<HashMap<String, i128>>);

impl HashTrieMap {
    pub fn new(items: Vec<(String, i128)>, pos: Pos) -> Self {
        if items.len() > 4096 {
            fail(pos, "rpds.HashTrieMap: input pair count exceeds subset limit 4096");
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
            fail(pos, "rpds.HashTrieMap: key exceeds subset limit 4096 UTF-8 bytes");
        }
    }
    pub fn insert(&self, key: String, value: i128, pos: Pos) -> Self {
        Self::check_key(&key, pos);
        if self.0.get(&key) == Some(&value) {
            return self.clone();
        }
        if self.0.len() == 4096 && !self.0.contains_key(&key) {
            fail(pos, "rpds.HashTrieMap: entry count exceeds subset limit 4096");
        }
        let mut map = (*self.0).clone();
        map.insert(key, value);
        Self(Rc::new(map))
    }
    pub fn len(&self) -> i128 {
        self.0.len() as i128
    }
    pub fn at(&self, key: String, pos: Pos) -> i128 {
        Self::check_key(&key, pos);
        self.0.get(&key).copied().unwrap_or_else(|| {
            fail(pos, "KeyError: missing rpds.HashTrieMap key")
        })
    }
}
