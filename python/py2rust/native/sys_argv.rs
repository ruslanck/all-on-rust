// Read-only startup argv values. The native executable name is discarded;
// callers explicitly pass the original Python script spelling first.
use super::py_rt::{fail, Pos};
use std::fmt::Write;
use std::sync::{Arc, OnceLock};
use std::ffi::OsString;

#[derive(Clone, PartialEq)]
pub struct Arguments(Arc<[String]>);

impl Arguments {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at(&self, n: i128, pos: Pos) -> String {
        if isize::try_from(n).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let i = if n < 0 { self.len() + n } else { n };
        if !(0..self.len()).contains(&i) { fail(pos, "IndexError: list index out of range"); }
        self.0[i as usize].clone()
    }
    pub fn cells(self) -> impl Iterator<Item=String> {
        (0..self.0.len()).map(move |i| self.0[i].clone())
    }
    pub fn text(&self) -> String {
        let mut out = String::from("[");
        for (i, s) in self.0.iter().enumerate() {
            if i != 0 { out.push_str(", "); }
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
        }
        out.push(']');
        out
    }
}


fn validate(args: impl IntoIterator<Item = OsString>, pos: Pos) -> Arguments {
    let mut values = Vec::new();
    let mut total = 0usize;
    for raw in args {
        let value = raw.into_string().unwrap_or_else(|_| fail(pos, "sys.argv requires Unicode scalar arguments"));
        if values.is_empty() && value.is_empty() {
            fail(pos, "sys.argv requires the original script argv[0] as the first runtime argument");
        }
        total = total.saturating_add(value.len());
        if values.len() >= 4096 || total > 1_048_576 {
            fail(pos, "sys.argv supports at most 4096 arguments and 1048576 UTF-8 bytes");
        }
        values.push(value);
    }
    if values.is_empty() {
        fail(pos, "sys.argv requires the original script argv[0] as the first runtime argument");
    }
    Arguments(values.into())
}

pub fn argv(pos: Pos) -> Arguments {
    // All supported aliases refer to the same immutable startup snapshot.
    static STARTUP: OnceLock<Arguments> = OnceLock::new();
    STARTUP.get_or_init(|| validate(std::env::args_os().skip(1), pos)).clone()
}
