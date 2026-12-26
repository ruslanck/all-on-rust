// An intentionally restricted XML 1.0 recognizer, with no I/O, external
// resolution, references, namespaces, special markup, or parser callbacks.
use super::py_rt::{fail, Pos};
use std::collections::BTreeSet;

const MAX_BYTES: usize = 65_536;
const MAX_DEPTH: usize = 32;
const MAX_ELEMENTS: usize = 4_096;
const MAX_ATTRIBUTES: usize = 32;
const MAX_NAME: usize = 128;

#[derive(Debug)]
pub struct Element {
    pub tag: String,
    pub text: Option<String>,
}

type Result<T> = std::result::Result<T, &'static str>;

struct Parser<'a> {
    input: &'a str,
    at: usize,
    elements: usize,
}

impl<'a> Parser<'a> {
    fn rest(&self) -> &'a str {
        &self.input[self.at..]
    }
    fn eat(&mut self, token: &str) -> bool {
        if self.rest().starts_with(token) {
            self.at += token.len();
            true
        } else {
            false
        }
    }
    fn whitespace(&mut self) -> bool {
        let n = self.rest().bytes().take_while(|b| matches!(b, b' ' | b'\t' | b'\n')).count();
        self.at += n;
        n > 0
    }
    fn name(&mut self) -> Result<&'a str> {
        let mut b = self.rest().bytes();
        if !matches!(b.next(), Some(b'a'..=b'z' | b'A'..=b'Z' | b'_')) {
            return Err("expected simple ASCII XML name");
        }
        let n = 1 + b.take_while(|v| v.is_ascii_alphanumeric() || matches!(v, b'_' | b'-' | b'.')).count();
        if n > MAX_NAME {
            return Err("XML name exceeds 128 bytes");
        }
        let name = &self.rest()[..n];
        self.at += n;
        Ok(name)
    }
    fn attribute_value(&mut self) -> Result<()> {
        let quote = match self.rest().as_bytes().first() {
            Some(b'\'') => '\'',
            Some(b'"') => '"',
            _ => return Err("expected quoted XML attribute value"),
        };
        self.at += 1;
        let n = self.rest().find(quote).ok_or("unterminated XML attribute")?;
        if self.rest()[..n].contains('<') {
            return Err("unexpected '<' in attribute");
        }
        self.at += n + 1;
        Ok(())
    }
    fn element(&mut self, depth: usize) -> Result<Element> {
        if depth > MAX_DEPTH || self.elements == MAX_ELEMENTS {
            return Err("XML depth or element count exceeds subset limits");
        }
        self.elements += 1;
        if !self.eat("<") {
            return Err("expected XML start tag");
        }
        let name = self.name()?;
        let mut attrs = BTreeSet::new();
        loop {
            let sep = self.whitespace();
            if self.eat("/>") {
                return Ok(Element { tag: name.to_owned(), text: None });
            }
            if self.eat(">") {
                break;
            }
            if !sep {
                return Err("expected attribute separator or end of start tag");
            }
            let key = self.name()?;
            if key == "xmlns" {
                return Err("XML namespaces are unsupported");
            }
            if attrs.len() >= MAX_ATTRIBUTES || !attrs.insert(key) {
                return Err("duplicate or too many attributes");
            }
            self.whitespace();
            if !self.eat("=") {
                return Err("expected '=' following XML attribute");
            }
            self.whitespace();
            self.attribute_value()?;
        }
        let mut text = None;
        let mut saw_child = false;
        loop {
            if self.eat("</") {
                if self.name()? != name {
                    return Err("mismatched XML end tag");
                }
                self.whitespace();
                if !self.eat(">") {
                    return Err("expected end of XML end tag");
                }
                return Ok(Element { tag: name.to_owned(), text });
            }
            if self.rest().starts_with('<') {
                self.element(depth + 1)?;
                saw_child = true;
            } else {
                let n = self.rest().find('<').ok_or("unterminated XML element")?;
                let run = &self.rest()[..n];
                if run.contains("]]>") {
                    return Err("unexpected CDATA terminator in XML text");
                }
                if !saw_child && !run.is_empty() {
                    text = Some(run.to_owned());
                }
                self.at += n;
            }
        }
    }
}

pub fn parse(source: &str) -> Result<Element> {
    // Limit and validate the entire document before any structural parsing.
    if source.len() > MAX_BYTES {
        return Err("XML source exceeds 65536 UTF-8 bytes");
    }
    if source.starts_with('\u{feff}') || source.contains('&') || source.contains("<!") || source.contains("<?") {
        return Err("BOM, references, DTD, declarations and special XML markup are unsupported");
    }
    if !source.chars().all(|c| matches!(c, '\t' | '\r' | '\n' | '\u{20}'..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}')) {
        return Err("invalid XML 1.0 character");
    }
    let input = source.replace("\r\n", "\n").replace('\r', "\n");
    let mut p = Parser { input: &input, at: 0, elements: 0 };
    p.whitespace();
    let root = p.element(1)?;
    p.whitespace();
    if !p.rest().is_empty() {
        return Err("unexpected content after XML root");
    }
    Ok(root)
}

fn checked(source: &str, pos: Pos) -> Element {
    parse(source).unwrap_or_else(|message| fail(pos, &format!("lxml subset XML error: {message}")))
}

pub fn tag(source: &str, pos: Pos) -> String {
    checked(source, pos).tag
}

pub fn text(source: &str, pos: Pos) -> Option<String> {
    checked(source, pos).text
}
