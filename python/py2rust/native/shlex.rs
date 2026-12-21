// POSIX shlex.split with comments disabled. Text (including punctuation) is
// data: no expansion, file lookup, shell, or process execution takes place.
use super::py_rt::{fail, Pos};
use std::fmt::Write;
use std::rc::Rc;

#[derive(Clone, PartialEq)]
pub struct Tokens(Rc<[String]>);

impl Tokens {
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

pub(super) fn tokenize(s: &str) -> Result<Vec<String>, &'static str> {
    let mut tokens = Vec::new();
    let mut word = String::new();
    let mut started = false;           // even '' and "" contribute an empty word
    let mut quote: Option<char> = None;
    let mut chars = s.chars();
    while let Some(c) = chars.next() {
        if let Some(q) = quote {
            if c == q { quote = None; }
            else if q == '"' && c == '\\' {
                let next = chars.next().ok_or("ValueError: No escaped character")?;
                if !matches!(next, '"' | '\\') { word.push('\\'); }
                word.push(next);
            } else { word.push(c); }
        } else {
            match c {
                ' ' | '\t' | '\r' | '\n' => {
                    if started {
                        tokens.push(std::mem::take(&mut word));
                        started = false;
                    }
                }
                '\'' | '"' => { started = true; quote = Some(c); }
                '\\' => {
                    started = true;
                    word.push(chars.next().ok_or("ValueError: No escaped character")?);
                }
                _ => { started = true; word.push(c); }
            }
        }
    }
    if quote.is_some() { return Err("ValueError: No closing quotation"); }
    if started { tokens.push(word); }
    Ok(tokens)
}

pub fn split(s: &str, pos: Pos) -> Tokens {
    Tokens(tokenize(s).unwrap_or_else(|message| fail(pos, message)).into())
}
