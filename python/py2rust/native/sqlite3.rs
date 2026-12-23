// Native subset of sqlite3's constant, parameter-only SELECT. Not a database
// engine: the compiler recognizes the literal query and emits its projections.
// No SQL parser at runtime, tables, transactions, SQLite library or I/O.
use super::py_rt::{fail, Pos};
use std::fmt;
use std::rc::Rc;

#[derive(Clone, Copy)]
pub struct Connection;

impl Connection {
    pub fn new() -> Self { Self }

    pub fn select(&self, parameters: Vec<i128>, pos: Pos) -> Row {
        Row::new(parameters, pos)
    }
}

#[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Row(Rc<[i128]>);

impl Row {
    pub(super) fn validate(parameters: Vec<i128>) -> Result<Self, &'static str> {
        if parameters.is_empty() || parameters.len() > 16 {
            return Err("sqlite3 subset requires 1..16 bound projections");
        }
        if parameters.iter().any(|&v| i64::try_from(v).is_err()) {
            return Err("OverflowError: Python int too large to convert to SQLite INTEGER");
        }
        Ok(Self(parameters.into()))
    }

    pub fn new(parameters: Vec<i128>, pos: Pos) -> Self {
        Self::validate(parameters).unwrap_or_else(|message| fail(pos, message))
    }

    pub fn len(&self) -> i128 { self.0.len() as i128 }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let i = if index < 0 { self.len() + index } else { index };
        if !(0..self.len()).contains(&i) {
            fail(pos, "IndexError: tuple index out of range");
        }
        self.0[i as usize]
    }

    pub fn cells(&self) -> impl Iterator<Item = i128> {
        self.0.to_vec().into_iter()
    }
}

impl fmt::Display for Row {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("(")?;
        for (i, value) in self.0.iter().enumerate() {
            if i != 0 { f.write_str(", ")?; }
            write!(f, "{value}")?;
        }
        if self.0.len() == 1 { f.write_str(",")?; }
        f.write_str(")")
    }
}
