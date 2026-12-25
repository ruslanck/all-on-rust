// Flat, checked JSON objects. Independently implemented native serializer
// and decoder for the pinned UltraJSON 6.1.0 valid-input intersection.
use super::py_rt::{fail, Pos};
use std::fmt::Write as _;

pub enum Scalar {
    Null,
    Boolean(bool),
    Integer(i128),
    Text(String),
}

fn quoted(out: &mut String, s: &str, ensure_ascii: bool, escape_slash: bool) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '/' if escape_slash => out.push_str("\\/"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c < ' ' || (ensure_ascii && c >= '\u{80}') => {
                for unit in c.encode_utf16(&mut [0u16; 2]) {
                    write!(out, "\\u{unit:04x}").unwrap();
                }
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

pub fn dumps(pairs: &[(&str, Scalar)], ensure_ascii: bool, escape_slash: bool) -> String {
    let mut out = String::from("{");
    for (i, (key, value)) in pairs.iter().enumerate() {
        if i != 0 { out.push(','); }
        quoted(&mut out, key, ensure_ascii, escape_slash);
        out.push(':');
        match value {
            Scalar::Null => out.push_str("null"),
            Scalar::Boolean(v) => out.push_str(if *v { "true" } else { "false" }),
            Scalar::Integer(v) => write!(out, "{v}").unwrap(),
            Scalar::Text(s) => quoted(&mut out, s, ensure_ascii, escape_slash),
        }
    }
    out.push('}');
    out
}

pub struct Object(Vec<(String, Scalar)>);

impl Object {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    fn get(&self, key: &str) -> &Scalar {
        &self.0.iter().find(|(k, _)| k == key).expect("checked JSON object field").1
    }
    pub fn int_at(&self, key: &str) -> i128 {
        match self.get(key) { Scalar::Integer(v) => *v, _ => unreachable!("checked JSON integer") }
    }
    pub fn bool_at(&self, key: &str) -> bool {
        match self.get(key) { Scalar::Boolean(v) => *v, _ => unreachable!("checked JSON boolean") }
    }
    pub fn str_at(&self, key: &str) -> String {
        match self.get(key) { Scalar::Text(v) => v.clone(), _ => unreachable!("checked JSON string") }
    }
    pub fn null_at(&self, key: &str) {
        match self.get(key) { Scalar::Null => (), _ => unreachable!("checked JSON null") }
    }
}

struct Parser<'a> { rest: &'a str }

impl<'a> Parser<'a> {
    fn ws(&mut self) { self.rest = self.rest.trim_start_matches([' ', '\t', '\r', '\n']); }
    fn eat(&mut self, s: &str) -> bool {
        if let Some(after) = self.rest.strip_prefix(s) {
            self.rest = after;
            true
        } else { false }
    }
    fn char(&mut self) -> Option<char> {
        let c = self.rest.chars().next()?;
        self.rest = &self.rest[c.len_utf8()..];
        Some(c)
    }
    fn unit(&mut self) -> Option<u16> {
        let mut unit = 0u16;
        for _ in 0..4 {
            unit = (unit << 4) | self.char()?.to_digit(16)? as u16;
        }
        Some(unit)
    }
    fn string(&mut self) -> Option<String> {
        if !self.eat("\"") { return None; }
        let mut out = String::new();
        loop {
            let c = self.char()?;
            match c {
                '"' => return Some(out),
                '\\' => out.push(match self.char()? {
                    '"' => '"', '\\' => '\\', '/' => '/',
                    'b' => '\u{8}', 'f' => '\u{c}', 'n' => '\n', 'r' => '\r', 't' => '\t',
                    'u' => {
                        let high = self.unit()?;
                        let cp = if (0xd800..=0xdbff).contains(&high) {
                            if !self.eat("\\u") { return None; }
                            let low = self.unit()?;
                            if !(0xdc00..=0xdfff).contains(&low) { return None; }
                            0x10000 + ((u32::from(high) - 0xd800) << 10) + (u32::from(low) - 0xdc00)
                        } else { u32::from(high) };
                        char::from_u32(cp)?
                    }
                    _ => return None,
                }),
                c if c < ' ' => return None,
                c => out.push(c),
            }
        }
    }
    fn integer(&mut self) -> Option<i128> {
        let text = self.rest;
        self.eat("-");
        let digits = self.rest.bytes().take_while(|b| b.is_ascii_digit()).count();
        if digits == 0 || (digits > 1 && self.rest.starts_with('0')) { return None; }
        self.rest = &self.rest[digits..];
        text[..text.len() - self.rest.len()].parse().ok()
    }
    fn scalar(&mut self) -> Option<Scalar> {
        self.ws();
        match self.rest.as_bytes().first().copied()? {
            b'"' => Some(Scalar::Text(self.string()?)),
            b't' if self.eat("true") => Some(Scalar::Boolean(true)),
            b'f' if self.eat("false") => Some(Scalar::Boolean(false)),
            b'n' if self.eat("null") => Some(Scalar::Null),
            b'-' | b'0'..=b'9' => Some(Scalar::Integer(self.integer()?)),
            _ => None,
        }
    }
    fn object(&mut self) -> Option<Object> {
        self.ws();
        if !self.eat("{") { return None; }
        self.ws();
        let mut fields: Vec<(String, Scalar)> = Vec::new();
        if !self.eat("}") {
            loop {
                self.ws();
                let key = self.string()?;
                if fields.len() == 64 || fields.iter().any(|(k, _)| k == &key) { return None; }
                self.ws();
                if !self.eat(":") { return None; }
                let value = self.scalar()?;
                fields.push((key, value));
                self.ws();
                if self.eat("}") { break; }
                if !self.eat(",") { return None; }
            }
        }
        self.ws();
        self.rest.is_empty().then_some(Object(fields))
    }
}

pub fn loads(source: &str, pos: Pos) -> Object {
    if source.len() > 4096 { fail(pos, "ujson source outside checked literal domain"); }
    Parser { rest: source }.object().unwrap_or_else(|| fail(pos, "ujson document outside checked literal grammar"))
}
