// A fresh read-only snapshot of a supported attrs record. The frontend emits
// the exact field names and binds them to the static record shape; no Python
// class metadata, conversion hooks or general-purpose dict implementation.
use super::py_rt::IntRecord;
use std::fmt;

#[derive(Clone)]
pub struct IntDict(std::rc::Rc<[(&'static str, i128)]>);

impl IntDict {
    pub fn unstructure(record: IntRecord, fields: &'static [&'static str]) -> Self {
        let values = fields.iter().enumerate()
            .map(|(index, &name)| (name, record.int_at(index)))
            .collect::<Vec<_>>();
        Self(values.into())
    }

    pub fn len(&self) -> i128 { self.0.len() as i128 }

    pub fn int_at(&self, key: &str) -> i128 {
        // Static schema membership is checked on every accepted branch.
        self.0.iter().find(|&(name, _)| *name == key)
            .expect("cattrs static schema invariant").1
    }
}

impl PartialEq for IntDict {
    fn eq(&self, rhs: &Self) -> bool {
        // Dict equality only depends on the mapping, not insertion order or
        // which attrs class provided it. Each key is unique, at most 64 total.
        self.0.len() == rhs.0.len() && self.0.iter().all(|pair| rhs.0.contains(pair))
    }
}

impl fmt::Display for IntDict {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("{")?;
        for (i, (name, value)) in self.0.iter().enumerate() {
            if i != 0 { f.write_str(", ")?; }
            // Names are prevalidated public ASCII identifiers, never arbitrary
            // string data: therefore Python's repr is always single-quoted.
            write!(f, "'{name}': {value}")?;
        }
        f.write_str("}")
    }
}
