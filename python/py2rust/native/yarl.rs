// Bounded native yarl 1.25.1 URL.path and URL.query, no I/O or networking.
use super::py_rt::{fail, Pos};
use std::rc::Rc;

#[derive(Clone)]
pub struct Url { path: Rc<str>, query: Query }
#[derive(Clone)]
pub struct Query(Rc<Vec<(String, String)>>);
#[derive(Clone, PartialEq)]
pub struct Values(Rc<Vec<String>>);

fn outside(pos: Pos) -> ! { fail(pos, "yarl URL: outside bounded ASCII HTTP(S) URL subset") }
fn unreserved(b: u8) -> bool { b.is_ascii_alphanumeric() || b"-._~".contains(&b) }
fn hex(b: u8) -> Option<u8> {
    match b {
        b'0'..=b'9' => Some(b - b'0'),
        b'a'..=b'f' => Some(b - b'a' + 10),
        b'A'..=b'F' => Some(b - b'A' + 10),
        _ => None,
    }
}
fn decode(s: &str, query: bool, pos: Pos) -> String {
    let bs = s.as_bytes();
    let mut result = String::new();
    let mut i = 0;
    while i < bs.len() {
        let b = bs[i];
        let value = if b == b'%' {
            if i + 2 >= bs.len() { outside(pos); }
            let a = hex(bs[i+1]).unwrap_or_else(|| outside(pos));
            let c = hex(bs[i+2]).unwrap_or_else(|| outside(pos));
            i += 2;
            a * 16 + c
        } else {
            if !unreserved(b) && !b"!$&'()*+,;=:@/".contains(&b) && !(query && b == b'?') {
                outside(pos);
            }
            if query && b == b'+' { b' ' } else { b }
        };
        if !(0x20..=0x7e).contains(&value) { outside(pos); }
        result.push(value as char);
        i += 1;
    }
    result
}
fn validate_host(host: &str, pos: Pos) {
    if host.is_empty() || host.len() > 253 || !host.bytes().any(|b| b.is_ascii_alphabetic()) { outside(pos); }
    for label in host.split('.') {
        if label.is_empty() || label.len() > 63 ||
            label.starts_with('-') || label.ends_with('-') ||
            !label.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-') { outside(pos); }
    }
}
impl Url {
    pub fn new(source: String, pos: Pos) -> Self {
        if source.is_empty() || source.len() > 4096 ||
            !source.bytes().all(|c| (0x21..=0x7e).contains(&c)) || source.contains('#') {
            outside(pos);
        }
        let rest = source.strip_prefix("https://").or_else(|| source.strip_prefix("http://")).unwrap_or_else(|| outside(pos));
        let end = rest.find(['/', '?']).unwrap_or(rest.len());
        validate_host(&rest[..end], pos);
        let suffix = &rest[end..];
        let (raw_path, raw_query) = suffix.split_once('?').unwrap_or((suffix, ""));
        let path = if raw_path.is_empty() { "/".to_owned() } else { decode(raw_path, false, pos) };
        if path.split('/').any(|p| p == "." || p == "..") { outside(pos); }
        let mut pairs = Vec::new();
        for field in raw_query.split('&').filter(|p| !p.is_empty()) {
            let (k,v) = field.split_once('=').unwrap_or((field,""));
            pairs.push((decode(k, true, pos), decode(v, true, pos)));
        }
        Self { path: path.into(), query: Query(Rc::new(pairs)) }
    }
    pub fn path(&self) -> String { self.path.to_string() }
    pub fn query(&self) -> Query { self.query.clone() }
}
impl Query {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    fn check_key(key: &str, pos: Pos) {
        if key.len() > 4096 { fail(pos, "yarl query key exceeds subset limit 4096 UTF-8 bytes"); }
    }
    pub fn at(&self, key: String, pos: Pos) -> String {
        Self::check_key(&key, pos);
        self.0.iter().find(|(k,_)| k == &key).map(|(_,v)| v.clone())
            .unwrap_or_else(|| fail(pos, "KeyError: missing yarl query key"))
    }
    pub fn getall(&self, key: String, pos: Pos) -> Values {
        Self::check_key(&key, pos);
        let matches: Vec<String> = self.0.iter().filter(|(k,_)| k == &key).map(|(_,v)| v.clone()).collect();
        if matches.is_empty() { fail(pos, "KeyError: missing yarl query key"); }
        Values(Rc::new(matches))
    }
}
impl Values {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at(&self, n: i128, pos: Pos) -> String {
        if isize::try_from(n).is_err() { fail(pos, "IndexError: cannot fit 'int' into an index-sized integer"); }
        let index = if n < 0 { n + self.len() } else { n };
        if !(0..self.len()).contains(&index) { fail(pos, "IndexError: list index out of range"); }
        self.0[index as usize].clone()
    }
    pub fn text(&self) -> String {
        let mut out = String::from("[");
        for (i,s) in self.0.iter().enumerate() {
            if i != 0 { out.push_str(", "); }
            let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
            out.push(quote);
            for c in s.chars() {
                if c == '\\' || c == quote { out.push('\\'); }
                out.push(c);
            }
            out.push(quote);
        }
        out.push(']');
        out
    }
}
