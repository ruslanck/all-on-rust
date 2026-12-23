// CPython 3.12.16: exception-only formatting of a plain builtin ValueError
// with zero arguments or one scalar Unicode string. The message is data;
// no exception construction, raising, traceback frames, source access or I/O.
use super::py_rt::{fail, Pos};
use std::fmt::Write;
use std::rc::Rc;

#[derive(Clone, PartialEq)]
pub struct Lines(Rc<str>);

pub fn format_value_error(message: &str) -> Lines {
    let line = if message.is_empty() {
        "ValueError\n".to_owned()
    } else {
        format!("ValueError: {message}\n")
    };
    Lines(line.into())
}

impl Lines {
    pub fn len(&self) -> i128 { 1 }
    pub fn at(&self, n: i128, pos: Pos) -> String {
        if isize::try_from(n).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        match n {
            0 | -1 => self.0.to_string(),
            _ => fail(pos, "IndexError: list index out of range"),
        }
    }
    pub fn cells(self) -> impl Iterator<Item=String> {
        std::iter::once(self.0.to_string())
    }
    pub fn text(&self) -> String {
        let s = &*self.0;
        let mut out = String::from("[");
        let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
        out.push(quote);
        for c in s.chars() {
            let v = c as u32;
            match c {
                '\t' => out.push_str("\\t"),
                '\n' => out.push_str("\\n"),
                '\r' => out.push_str("\\r"),
                _ if c == '\\' || c == quote => { out.push('\\'); out.push(c); }
                _ if data::PRINTABLE_TOGGLES.partition_point(|&n| n <= v) % 2 == 1 => out.push(c),
                _ if v <= 0xff => write!(out, "\\x{v:02x}").unwrap(),
                _ if v <= 0xffff => write!(out, "\\u{v:04x}").unwrap(),
                _ => write!(out, "\\U{v:08x}").unwrap(),
            }
        }
        out.push(quote);
        out.push(']');
        out
    }
}
