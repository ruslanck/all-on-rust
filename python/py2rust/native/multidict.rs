// Bounded native multidict 7.3.0, case-sensitive str keys to signed i128 values.
use super::py_rt::{fail, IntList, Pos};
use std::rc::Rc;

#[derive(Clone)]
pub struct MultiDict(Rc<Vec<(String, i128)>>);

impl MultiDict {
    pub fn new(items: Vec<(String, i128)>, pos: Pos) -> Self {
        if items.len() > 4096 {
            fail(pos, "MultiDict: input pair count exceeds subset limit 4096");
        }
        for (key, _) in &items {
            Self::check_key(key, pos);
        }
        Self(Rc::new(items))
    }
    pub fn new_literals(items: &[(&str, i128)], pos: Pos) -> Self {
        Self::new(items.iter().map(|(key, value)| ((*key).to_owned(), *value)).collect(), pos)
    }
    fn check_key(key: &str, pos: Pos) {
        if key.len() > 4096 {
            fail(pos, "MultiDict: key exceeds subset limit 4096 UTF-8 bytes");
        }
    }
    pub fn getall(&self, key: String, pos: Pos) -> IntList {
        Self::check_key(&key, pos);
        let matches: Vec<i128> = self.0.iter().filter(|(k, _)| k == &key).map(|(_, v)| *v).collect();
        if matches.is_empty() {
            fail(pos, "KeyError: missing MultiDict key");
        }
        IntList::new(matches)
    }
    pub fn len(&self) -> i128 {
        self.0.len() as i128
    }
}
