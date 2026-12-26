// A deliberately small XML 1.0 grammar: one root, bounded depth and no
// references, namespaces, other markup, input services or parser callbacks.
use super::py_rt::{fail, Pos};
use std::collections::BTreeSet;

const MAX_BYTES: usize = 65_536;
const MAX_DEPTH: usize = 32;
const MAX_ELEMENTS: usize = 4_096;
const MAX_ATTRIBUTES: usize = 32;
const MAX_NAME: usize = 128;

// Root-only read-only projection of an admitted plain XML element.
pub struct Element {
    tag: String,
    text: Option<String>,
    attributes: Vec<(String, String)>,
}

impl Element {
    pub fn tag(&self) -> String { self.tag.clone() }
    pub fn text(&self) -> Option<String> { self.text.clone() }
    pub fn get(&self, name: &str) -> Option<String> {
        self.attributes.iter().find(|(key, _)| key == name).map(|(_, val)| val.clone())
    }
}

struct ParseFailure {
    offset: usize,
    message: &'static str,
}

type Result<T> = std::result::Result<T, ParseFailure>;

struct Parser<'a> {
    input: &'a str,
    at: usize,
    elements: usize,
    root: Option<Element>,
}

impl<'a> Parser<'a> {
    fn error<T>(&self, message: &'static str) -> Result<T> {
        Err(ParseFailure { offset: self.at, message })
    }

    fn rest(&self) -> &'a str {
        &self.input[self.at..]
    }

    fn consume(&mut self, token: &str) -> bool {
        if self.rest().starts_with(token) {
            self.at += token.len();
            true
        } else {
            false
        }
    }

    fn skip_whitespace(&mut self) -> bool {
        let amount = self.rest().bytes().take_while(|b| matches!(b, b' ' | b'\t' | b'\n')).count();
        self.at += amount;
        amount > 0
    }

    fn name(&mut self) -> Result<&'a str> {
        let mut bytes = self.rest().bytes();
        if !matches!(bytes.next(), Some(b'a'..=b'z' | b'A'..=b'Z' | b'_')) {
            return self.error("expected a simple ASCII XML name");
        }
        let length = 1 + bytes.take_while(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-')).count();
        if length > MAX_NAME {
            return self.error("XML name exceeds the 128-byte limit");
        }
        let result = &self.rest()[..length];
        self.at += length;
        Ok(result)
    }

    fn quoted_attribute(&mut self) -> Result<String> {
        let delimiter = match self.rest().as_bytes().first() {
            Some(b'\'') => '\'',
            Some(b'"') => '"',
            _ => return self.error("expected a quoted XML attribute value"),
        };
        self.at += 1;
        let Some(end) = self.rest().find(delimiter) else {
            return self.error("unterminated XML attribute value");
        };
        if self.rest()[..end].contains('<') {
            return self.error("unexpected '<' in an XML attribute value");
        }
        // XML 1.0 normalizes literal attribute whitespace to spaces after EOL normalization.
        let result = self.rest()[..end].replace(['\n', '\t'], " ");
        self.at += end + 1;
        Ok(result)
    }

    fn element(&mut self, depth: usize) -> Result<()> {
        if depth > MAX_DEPTH {
            return self.error("XML nesting exceeds 32 levels");
        }
        if self.elements == MAX_ELEMENTS {
            return self.error("XML element limit of 4096 exceeded");
        }
        self.elements += 1;
        if !self.consume("<") {
            return self.error("expected an XML element");
        }
        if self.rest().starts_with(['!', '?']) {
            return self.error("XML declarations, DTD, comments, CDATA and processing instructions are unsupported");
        }
        let name = self.name()?;
        let mut attributes = BTreeSet::new();
        let mut values = Vec::new();
        loop {
            let separated = self.skip_whitespace();
            if self.consume("/>") {
                if depth == 1 {
                    self.root = Some(Element { tag: name.to_owned(), text: None, attributes: values });
                }
                return Ok(());
            }
            if self.consume(">") {
                break;
            }
            if !separated {
                return self.error("expected XML attribute whitespace or the end of the start tag");
            }
            let attribute = self.name()?;
            if attribute == "xmlns" {
                return self.error("XML namespaces are unsupported");
            }
            if attributes.len() == MAX_ATTRIBUTES {
                return self.error("XML attribute limit of 32 per element exceeded");
            }
            if !attributes.insert(attribute) {
                return self.error("duplicate XML attribute");
            }
            self.skip_whitespace();
            if !self.consume("=") {
                return self.error("expected '=' after the XML attribute name");
            }
            self.skip_whitespace();
            let value = self.quoted_attribute()?;
            if depth == 1 { values.push((attribute.to_owned(), value)); }
        }

        // ElementTree's .text excludes descendants and tails; absent text is None.
        let mut first_text = None;
        let mut saw_child = false;
        loop {
            if self.consume("</") {
                if self.name()? != name {
                    return self.error("mismatched XML end tag");
                }
                self.skip_whitespace();
                if !self.consume(">") {
                    return self.error("expected '>' at the end of an XML end tag");
                }
                if depth == 1 {
                    self.root = Some(Element { tag: name.to_owned(), text: first_text.map(str::to_owned), attributes: values });
                }
                return Ok(());
            }
            if self.rest().starts_with('<') {
                self.element(depth + 1)?;
                saw_child = true;
            } else if let Some(end) = self.rest().find('<') {
                let text = &self.rest()[..end];
                if text.contains("]]>") {
                    return self.error("unexpected CDATA terminator in XML text");
                }
                if !saw_child {
                    first_text = Some(text);
                }
                self.at += end;
            } else {
                return self.error("unterminated XML element");
            }
        }
    }
}

fn parse(source: &str) -> Result<Element> {
    if source.len() > MAX_BYTES {
        return Err(ParseFailure { offset: 0, message: "XML exceeds 65536 UTF-8 bytes" });
    }
    // Normalize EOLs before tokenizing, as required by XML 1.0. All positions are
    // byte offsets relative to normalized XML rather than Python's columns.
    let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
    for (offset, ch) in normalized.char_indices() {
        let message = if ch == '&' {
            Some("XML entity and character references are unsupported")
        } else if !matches!(ch, '\t' | '\n' | '\u{20}'..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}') {
            Some("character is not allowed in XML 1.0")
        } else {
            None
        };
        if let Some(message) = message {
            return Err(ParseFailure { offset, message });
        }
    }
    let mut parser = Parser { input: &normalized, at: 0, elements: 0, root: None };
    parser.skip_whitespace();
    parser.element(1)?;
    parser.skip_whitespace();
    if !parser.rest().is_empty() {
        return parser.error("unexpected data after the XML root");
    }
    parser.root.ok_or(ParseFailure { offset: 0, message: "missing XML root" })
}

pub fn fromstring(source: &str, pos: Pos) -> Element {
    parse(source).unwrap_or_else(|error| {
        fail(pos, &format!(
            "defusedxml.ElementTree restricted XML error: {} (XML byte offset {})",
            error.message, error.offset,
        ))
    })
}
