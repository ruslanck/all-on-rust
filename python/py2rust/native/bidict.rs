// Bounded read-only bidict 0.24.1 str-to-str mapping.
use super::py_rt::{fail, Pos};
use std::collections::HashMap;
use std::rc::Rc;

struct PairMaps {
    forward: HashMap<String, String>,
    backward: HashMap<String, String>,
}

#[derive(Clone)]
pub struct Map {
    maps: Rc<PairMaps>,
    reversed: bool,
}

impl Map {
    pub fn new_literals(items: &[(&str, &str)], pos: Pos) -> Self {
        if items.len() > 4096 {
            fail(pos, "bidict: input pair count exceeds subset limit 4096");
        }
        let owned = items.iter().map(|(key, value)| {
            ((*key).to_owned(), (*value).to_owned())
        }).collect();
        Self::new(owned, pos)
    }

    pub fn new(items: Vec<(String, String)>, pos: Pos) -> Self {
        if items.len() > 4096 {
            fail(pos, "bidict: input pair count exceeds subset limit 4096");
        }
        let mut forward = HashMap::with_capacity(items.len());
        // Evaluate the Python dict first (values have already evaluated
        // in source order before this call). Later duplicate keys overwrite.
        for (key, value) in items {
            if key.len() > 4096 || value.len() > 4096 {
                fail(pos, "bidict: string exceeds subset limit 4096 UTF-8 bytes");
            }
            forward.insert(key, value);
        }
        let mut backward = HashMap::with_capacity(forward.len());
        for (key, value) in &forward {
            if backward.insert(value.clone(), key.clone()).is_some() {
                fail(pos, "ValueDuplicationError: duplicate bidict value");
            }
        }
        Self { maps: Rc::new(PairMaps { forward, backward }), reversed: false }
    }

    pub fn inverse(&self) -> Self {
        Self { maps: self.maps.clone(), reversed: !self.reversed }
    }

    fn active(&self) -> &HashMap<String, String> {
        if self.reversed { &self.maps.backward } else { &self.maps.forward }
    }

    pub fn len(&self) -> i128 {
        self.active().len() as i128
    }

    pub fn at(&self, key: String, pos: Pos) -> String {
        if key.len() > 4096 {
            fail(pos, "bidict: string exceeds subset limit 4096 UTF-8 bytes");
        }
        self.active().get(&key).cloned().unwrap_or_else(|| {
            fail(pos, "KeyError: missing bidict key")
        })
    }
}
