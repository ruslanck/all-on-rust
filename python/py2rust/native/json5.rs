// Bounded JSON5 object parser, independently implemented from format grammar.
// Only the documented flat scalar subset is admitted by the translator.
use crate::py_rt::{fail, Pos};

#[derive(Debug)]
enum Scalar { Int(i128), Bool(bool), Text(String), Null }
pub struct Object(Vec<(String, Scalar)>);
impl Object {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    fn get(&self, key: &str) -> &Scalar {
        &self.0.iter().find(|(k, _)| k == key).expect("checked JSON5 key").1
    }
    pub fn int_at(&self, key: &str) -> i128 {
        match self.get(key) { Scalar::Int(v) => *v, _ => unreachable!("checked JSON5 int") }
    }
    pub fn bool_at(&self, key: &str) -> bool {
        match self.get(key) { Scalar::Bool(v) => *v, _ => unreachable!("checked JSON5 bool") }
    }
    pub fn str_at(&self, key: &str) -> String {
        match self.get(key) { Scalar::Text(v) => v.clone(), _ => unreachable!("checked JSON5 string") }
    }
    pub fn null_at(&self, key: &str) {
        match self.get(key) { Scalar::Null => (), _ => unreachable!("checked JSON5 null") }
    }
}
struct Parser<'a> { rest: &'a str }
fn ws_char(c: char) -> bool { matches!(c, ' ' | '\t' | '\r' | '\n' | '\u{2028}' | '\u{2029}') }
fn line_end(c: char) -> bool { matches!(c, '\r' | '\n' | '\u{2028}' | '\u{2029}') }
fn key_start(c: char) -> bool { c.is_ascii_alphabetic() || matches!(c, '_' | '$') }
fn key_continue(c: char) -> bool { key_start(c) || c.is_ascii_digit() }
impl<'a> Parser<'a> {
    fn peek(&self) -> Option<char> { self.rest.chars().next() }
    fn char(&mut self) -> Option<char> {
        let c = self.peek()?;
        self.rest = &self.rest[c.len_utf8()..];
        Some(c)
    }
    fn eat(&mut self, s: &str) -> bool {
        if let Some(after) = self.rest.strip_prefix(s) { self.rest = after; true } else { false }
    }
    fn ws(&mut self) -> Option<()> {
        loop {
            self.rest = self.rest.trim_start_matches(ws_char);
            if self.eat("//") {
                self.rest = &self.rest[self.rest.find(line_end).unwrap_or(self.rest.len())..];
            } else if self.eat("/*") {
                self.rest = &self.rest[self.rest.find("*/")? + 2..];
            } else { return Some(()); }
        }
    }
    fn string(&mut self) -> Option<String> {
        let delimiter = self.char()?;
        if !matches!(delimiter, '"' | '\'') { return None; }
        let mut out = String::new();
        loop {
            let c = self.char()?;
            if c == delimiter { return Some(out); }
            match c {
                '\\' => out.push(match self.char()? {
                    '"' => '"', '\'' => '\'', '\\' => '\\', '/' => '/',
                    'b' => '\u{8}', 'f' => '\u{c}', 'n' => '\n', 'r' => '\r', 't' => '\t',
                    'u' => {
                        let mut unit = 0u32;
                        for _ in 0..4 {
                            let h = self.char()?;
                            if !h.is_ascii_hexdigit() { return None; }
                            unit = (unit << 4) | h.to_digit(16)?;
                        }
                        char::from_u32(unit)?
                    },
                    _ => return None,
                }),
                c if c < ' ' => return None,
                c => out.push(c),
            }
        }
    }
    fn key(&mut self) -> Option<String> {
        match self.peek()? {
            '"' | '\'' => self.string(),
            c if key_start(c) => {
                let start = self.rest;
                self.char()?;
                while self.peek().is_some_and(key_continue) { self.char()?; }
                Some(start[..start.len()-self.rest.len()].to_owned())
            },
            _ => None,
        }
    }
    fn integer(&mut self) -> Option<i128> {
        let start = self.rest;
        if !self.eat("-") { self.eat("+"); }
        let digits = self.rest.bytes().take_while(|b| b.is_ascii_digit()).count();
        if digits == 0 || (digits > 1 && self.rest.starts_with('0')) { return None; }
        self.rest = &self.rest[digits..];
        start[..start.len()-self.rest.len()].parse().ok()
    }
    fn scalar(&mut self) -> Option<Scalar> {
        self.ws()?;
        match self.peek()? {
            '"' | '\'' => Some(Scalar::Text(self.string()?)),
            't' if self.eat("true") => Some(Scalar::Bool(true)),
            'f' if self.eat("false") => Some(Scalar::Bool(false)),
            'n' if self.eat("null") => Some(Scalar::Null),
            '+' | '-' | '0'..='9' => Some(Scalar::Int(self.integer()?)),
            _ => None,
        }
    }
    fn parse(&mut self) -> Option<Object> {
        self.ws()?;
        if !self.eat("{") { return None; }
        self.ws()?;
        let mut fields: Vec<(String, Scalar)> = Vec::new();
        if !self.eat("}") {
            loop {
                self.ws()?;
                let key = self.key()?;
                if fields.len() == 64 || fields.iter().any(|(k,_)| k == &key) { return None; }
                self.ws()?;
                if !self.eat(":") { return None; }
                let val = self.scalar()?;
                fields.push((key,val));
                self.ws()?;
                if self.eat("}") { break; }
                if !self.eat(",") { return None; }
                self.ws()?;
                if self.eat("}") { break; }
            }
        }
        self.ws()?;
        self.rest.is_empty().then_some(Object(fields))
    }
}
pub fn loads(source: &str, pos: Pos) -> Object {
    if source.len() > 4096 { fail(pos, "json5 source outside bounded literal domain"); }
    Parser { rest: source }.parse().unwrap_or_else(|| fail(pos, "json5 source outside checked object grammar"))
}
