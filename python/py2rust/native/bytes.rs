// Immutable owned bytes. Cloning a binding shares the backing data, not a mutable buffer.
use super::py_rt::{fail, Pos};
use std::rc::Rc;

#[derive(Clone, PartialEq, Eq)]
pub struct Bytes(Rc<[u8]>);

impl Bytes {
    pub fn from_slice(value: &[u8]) -> Self { Self(Rc::from(value)) }
    pub fn from_vec(value: Vec<u8>) -> Self { Self(Rc::from(value)) }
    pub fn as_slice(&self) -> &[u8] { &self.0 }
    pub fn len(&self) -> i128 { self.0.len() as i128 }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let i = if index < 0 { self.len() + index } else { index };
        if !(0..self.len()).contains(&i) { fail(pos, "IndexError: index out of range"); }
        self.0[i as usize] as i128
    }

    pub fn text(&self) -> String {
        // CPython normally uses single quotes, except when switching to double
        // quotes avoids escaping a single quote without introducing another escape.
        let quote = if self.0.contains(&b'\'') && !self.0.contains(&b'"') { b'"' } else { b'\'' };
        const HEX: &[u8; 16] = b"0123456789abcdef";
        let mut out = String::new();
        out.push('b');
        out.push(quote as char);
        for &c in self.0.iter() {
            match c {
                b'\\' => out.push_str("\\\\"),
                b'\n' => out.push_str("\\n"),
                b'\r' => out.push_str("\\r"),
                b'\t' => out.push_str("\\t"),
                x if x == quote => { out.push('\\'); out.push(x as char); }
                32..=126 => out.push(c as char),
                _ => {
                    out.push_str("\\x");
                    out.push(HEX[(c >> 4) as usize] as char);
                    out.push(HEX[(c & 15) as usize] as char);
                }
            }
        }
        out.push(quote as char);
        out
    }
}
