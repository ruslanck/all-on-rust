// Bounded XML literal parser for xmltodict's immediate scalar projection.
// This parser recognizes a single simple element only; no input services,
// declarations, DTD, namespaces, callbacks or general entity expansion.
use super::py_rt::{fail, Pos};

const CAP: usize = 4096;
const MAX_NAME: usize = 128;
const MAX_ATTR: usize = 32;

struct Root {
    name: String,
    attrs: Vec<(String, String)>,
    text: Option<String>,
}

fn xml_char(c: char) -> bool {
    matches!(c, '\t' | '\n' | '\r' | '\u{20}'..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}')
}

fn xml_space(b: u8) -> bool { matches!(b, b' ' | b'\t' | b'\n') }
fn name_start(b: u8) -> bool { b.is_ascii_alphabetic() || b == b'_' }
fn name_continue(b: u8) -> bool { name_start(b) || b.is_ascii_digit() || matches!(b, b'.' | b'-') }

struct Parser<'a> {
    rest: &'a str,
    pos: Pos,
}

impl<'a> Parser<'a> {
    fn bad<T>(&self) -> T { fail(self.pos, "xmltodict XML outside bounded single-element grammar") }
    fn take(&mut self, prefix: &str) -> bool {
        if let Some(tail) = self.rest.strip_prefix(prefix) { self.rest = tail; true } else { false }
    }
    fn space(&mut self) -> bool {
        let n = self.rest.bytes().take_while(|&b| xml_space(b)).count();
        self.rest = &self.rest[n..];
        n != 0
    }
    fn name(&mut self) -> &'a str {
        if !self.rest.as_bytes().first().copied().is_some_and(name_start) { return self.bad(); }
        let n = self.rest.bytes().take_while(|&b| name_continue(b)).count();
        if n > MAX_NAME { return self.bad(); }
        let key = &self.rest[..n];
        if key == "xmlns" { return self.bad(); }
        self.rest = &self.rest[n..];
        key
    }
    fn decode(&self, mut raw: &str, attr: bool) -> String {
        if raw.contains('<') || (!attr && raw.contains("]]>")) { return self.bad(); }
        let mut out = String::new();
        while !raw.is_empty() {
            if raw.starts_with('&') {
                let mut found = None;
                for (encoded, c) in [("&amp;",'&'),("&lt;",'<'),("&gt;",'>'),("&apos;",'\''),("&quot;",'"')] {
                    if raw.starts_with(encoded) { found = Some((encoded.len(), c)); break; }
                }
                let Some((n,c)) = found else { return self.bad(); };
                out.push(c);
                raw = &raw[n..];
            } else {
                let c = raw.chars().next().unwrap();
                out.push(if attr && matches!(c, '\t' | '\n') { ' ' } else { c });
                raw = &raw[c.len_utf8()..];
            }
        }
        out
    }
}

fn parse(source: &str, pos: Pos) -> Root {
    if source.len() > CAP || !source.chars().all(xml_char) {
        fail(pos, "xmltodict XML outside size/character limits");
    }
    let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
    let mut p = Parser { rest: &normalized, pos };
    p.space();
    if !p.take("<") { return p.bad(); }
    let name = p.name();
    let mut attrs = Vec::new();
    let mut text = None;
    loop {
        let separated = p.space();
        if p.take("/>") { break; }
        if p.take(">") {
            let Some(end) = p.rest.find('<') else { return p.bad(); };
            let raw = &p.rest[..end];
            let decoded = p.decode(raw, false);
            let trimmed = decoded.trim_matches(|c: char| c.is_whitespace() || matches!(c,'\u{1c}'..='\u{1f}'));
            if !trimmed.is_empty() { text = Some(trimmed.to_owned()); }
            p.rest = &p.rest[end..];
            if !p.take("</") || p.name() != name { return p.bad(); }
            p.space();
            if !p.take(">") { return p.bad(); }
            break;
        }
        if !separated || attrs.len() == MAX_ATTR { return p.bad(); }
        let key = p.name();
        if attrs.iter().any(|(k, _): &(String, String)| k == key) { return p.bad(); }
        p.space();
        if !p.take("=") { return p.bad(); }
        p.space();
        let quote = match p.rest.as_bytes().first() {
            Some(b'\'') => '\'',
            Some(b'"') => '"',
            _ => return p.bad(),
        };
        p.rest = &p.rest[1..];
        let Some(end) = p.rest.find(quote) else { return p.bad(); };
        let value = p.decode(&p.rest[..end], true);
        p.rest = &p.rest[end+1..];
        attrs.push((key.to_owned(), value));
    }
    p.space();
    if !p.rest.is_empty() { return p.bad(); }
    Root { name: name.to_owned(), attrs, text }
}

fn root(source: &str, name: &str, pos: Pos) -> Root {
    let v = parse(source, pos);
    if v.name != name { fail(pos, "xmltodict root projection mismatch"); }
    v
}

pub fn root_scalar(source: &str, name: &str, pos: Pos) -> String {
    let v = root(source, name, pos);
    if !v.attrs.is_empty() { fail(pos, "xmltodict expected scalar root"); }
    v.text.unwrap_or_else(|| fail(pos, "xmltodict expected text root"))
}
pub fn root_null(source: &str, name: &str, pos: Pos) {
    let v = root(source, name, pos);
    if !v.attrs.is_empty() || v.text.is_some() { fail(pos, "xmltodict expected null root"); }
}
pub fn field(source: &str, name: &str, key: &str, pos: Pos) -> String {
    let v = root(source, name, pos);
    if v.attrs.is_empty() { fail(pos, "xmltodict expected attributed root"); }
    if key == "#text" {
        return v.text.unwrap_or_else(|| fail(pos, "xmltodict expected known text field"));
    }
    let Some(key) = key.strip_prefix('@') else { fail(pos, "xmltodict expected attribute projection"); };
    v.attrs.into_iter().find(|(k,_)| k == key).map(|(_,value)| value)
        .unwrap_or_else(|| fail(pos, "xmltodict expected known attribute"))
}
