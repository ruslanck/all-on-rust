// Typed immutable BaseModel and read-only model_dump snapshots.
// All supported validation is exact static type checking in the frontend.
use std::{fmt, rc::Rc};

#[derive(Clone, PartialEq)]
pub enum Field { Int(i128), Str(String) }

#[derive(Clone)]
pub struct Map(Rc<[(&'static str, Field)]>);

impl Map {
    fn field(&self, key: &str) -> &Field {
        &self.0.iter().find(|(name, _)| *name == key).expect("static key").1
    }
    pub fn int_at(&self, key: &str) -> i128 {
        match self.field(key) { Field::Int(n) => *n, _ => unreachable!("static type") }
    }
    pub fn str_at(&self, key: &str) -> String {
        match self.field(key) { Field::Str(s) => s.clone(), _ => unreachable!("static type") }
    }
    pub fn len(&self) -> i128 { self.0.len() as i128 }
}
impl PartialEq for Map {
    fn eq(&self, rhs: &Self) -> bool {
        self.0.len() == rhs.0.len() && self.0.iter().all(|pair| rhs.0.contains(pair))
    }
}
#[derive(Clone)]
pub struct Model(Map);
impl Model {
    pub fn new(mut pairs: Vec<(usize, (&'static str, Field))>) -> Self {
        // Rust evaluates Vec entries in lexical keyword order; only storage
        // is reordered, matching Python's declaration-ordered model_dump.
        pairs.sort_unstable_by_key(|(i, _)| *i);
        Self(Map(pairs.into_iter().map(|(_, p)| p).collect::<Vec<_>>().into()))
    }
    pub fn model_dump(&self) -> Map { Map(self.0.0.to_vec().into()) }
    pub fn int_at(&self, key: &str) -> i128 { self.0.int_at(key) }
    pub fn str_at(&self, key: &str) -> String { self.0.str_at(key) }
}
fn repr(s: &str, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    write!(f, "{quote}")?;
    for c in s.chars() {
        let n = c as u32;
        match c {
            '\\' => f.write_str("\\\\")?,
            '\t' => f.write_str("\\t")?,
            '\n' => f.write_str("\\n")?,
            '\r' => f.write_str("\\r")?,
            c if c == quote => write!(f, "\\{c}")?,
            c if data::PRINTABLE_TOGGLES.partition_point(|v| *v <= n) % 2 == 1 => write!(f, "{c}")?,
            _ if n <= 0xff => write!(f, "\\x{n:02x}")?,
            _ if n <= 0xffff => write!(f, "\\u{n:04x}")?,
            _ => write!(f, "\\U{n:08x}")?,
        }
    }
    write!(f, "{quote}")
}
impl fmt::Display for Map {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("{")?;
        for (i,(key,val)) in self.0.iter().enumerate() {
            if i != 0 { f.write_str(", ")?; }
            write!(f, "'{key}': ")?;
            match val { Field::Int(n) => write!(f, "{n}")?, Field::Str(s) => repr(s, f)? }
        }
        f.write_str("}")
    }
}
