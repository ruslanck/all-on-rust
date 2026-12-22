// PurePosixPath lexical properties, CPython 3.12.16. No host paths or filesystem calls.
use super::py_rt::{fail, Pos};
use std::fmt::{self, Write};
use std::rc::Rc;

struct Parsed {
    root: &'static str,
    tail: Vec<String>,
}

fn parse(args: &[&str]) -> Parsed {
    // posixpath.join semantics: an absolute argument replaces the accumulated
    // path, while a relative argument follows it with a separator as needed.
    let mut path = String::new();
    for &arg in args {
        if arg.starts_with('/') {
            path.clear();
        } else if !path.is_empty() && !path.ends_with('/') {
            path.push('/');
        }
        path.push_str(arg);
    }
    let root = if path.starts_with("//") && !path.starts_with("///") {
        "//"
    } else if path.starts_with('/') {
        "/"
    } else {
        ""
    };
    let tail = path.split('/').filter(|p| !p.is_empty() && *p != ".")
        .map(str::to_owned).collect();
    Parsed { root, tail }
}

pub fn name(args: &[&str]) -> String {
    parse(args).tail.pop().unwrap_or_default()
}

pub fn suffix(args: &[&str]) -> String {
    let last = name(args);
    match last.rfind('.') {
        Some(i) if i > 0 && i < last.len() - 1 => last[i..].to_owned(),
        _ => String::new(),
    }
}

#[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Parts(Rc<[String]>);

pub fn parts(args: &[&str]) -> Parts {
    let Parsed { root, mut tail } = parse(args);
    if !root.is_empty() {
        tail.insert(0, root.to_owned());
    }
    Parts(tail.into())
}

impl Parts {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at(&self, n: i128, pos: Pos) -> String {
        if isize::try_from(n).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let i = if n < 0 { self.len() + n } else { n };
        if !(0..self.len()).contains(&i) { fail(pos, "IndexError: tuple index out of range"); }
        self.0[i as usize].clone()
    }
    pub fn text(&self) -> String { self.to_string() }
}

impl fmt::Display for Parts {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_char('(')?;
        for (i, s) in self.0.iter().enumerate() {
            if i != 0 { out.write_str(", ")?; }
            let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
            out.write_char(quote)?;
            for c in s.chars() {
                let v = c as u32;
                match c {
                    '\t' => out.write_str("\\t")?,
                    '\n' => out.write_str("\\n")?,
                    '\r' => out.write_str("\\r")?,
                    _ if c == '\\' || c == quote => { out.write_char('\\')?; out.write_char(c)?; }
                    _ if data::PRINTABLE_TOGGLES.partition_point(|&n| n <= v) % 2 == 1 => out.write_char(c)?,
                    _ if v <= 0xff => write!(out, "\\x{v:02x}")?,
                    _ if v <= 0xffff => write!(out, "\\u{v:04x}")?,
                    _ => write!(out, "\\U{v:08x}")?,
                }
            }
            out.write_char(quote)?;
        }
        if self.0.len() == 1 { out.write_char(',')?; }
        out.write_char(')')
    }
}
