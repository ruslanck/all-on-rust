// Recognizer for a deliberately bounded flat HTML fragment subset.
// No external data, network, references, scripting, custom parser or HTML5
// error recovery. Only simple paired elements and raw scalar text.
use super::py_rt::{fail, Pos};

const MAX_BYTES: usize = 65_536;
const MAX_CHILDREN: usize = 4_096;
const XHTML: &str = "{http://www.w3.org/1999/xhtml}";

#[derive(Debug)]
pub struct Element {
    pub tag: String,
    pub text: Option<String>,
}

type Result<T> = std::result::Result<T, &'static str>;

struct Parser<'a> {
    input: &'a str,
    at: usize,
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
    fn name(&mut self) -> Result<String> {
        let n = self.rest().bytes().take_while(|c| c.is_ascii_alphabetic()).count();
        let name = self.rest()[..n].to_ascii_lowercase();
        if !matches!(name.as_str(), "div" | "span" | "p" | "b" | "i" | "em" | "strong" | "u") {
            return Err("unsupported HTML fragment element");
        }
        self.at += n;
        Ok(name)
    }
    fn end(&mut self) -> Result<()> {
        self.at += self.rest().bytes().take_while(|c| matches!(c, b' ' | b'\t' | b'\n')).count();
        if !self.eat(">") {
            return Err("attributes, self-closing markup and malformed tags are unsupported");
        }
        Ok(())
    }
    fn element(&mut self, namespace: bool) -> Result<Element> {
        if !self.eat("<") {
            return Err("expected HTML start tag");
        }
        let name = self.name()?;
        self.end()?;
        let n = self.rest().find('<').ok_or("unclosed HTML element")?;
        let text = if n == 0 { None } else { Some(self.rest()[..n].to_owned()) };
        self.at += n;
        if !self.eat("</") {
            return Err("nested elements and special markup are unsupported");
        }
        if self.name()? != name {
            return Err("mismatched HTML end tag");
        }
        self.end()?;
        let tag = if namespace { format!("{XHTML}{name}") } else { name };
        Ok(Element { tag, text })
    }
}

pub fn parse(source: &str, namespace: bool) -> Result<Vec<Element>> {
    if source.len() > MAX_BYTES {
        return Err("HTML fragment exceeds 65536 UTF-8 bytes");
    }
    // Reject references and special markup before parsing the structure.
    if source.contains('&') || source.contains("<!") || source.contains("<?") {
        return Err("references, DTD, comments and special markup are unsupported");
    }
    if !source.chars().all(|c| matches!(c, '\t' | '\r' | '\n' | '\u{20}'..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}')) {
        return Err("unsupported HTML fragment character");
    }
    let input = source.replace("\r\n", "\n").replace('\r', "\n");
    let mut p = Parser { input: &input, at: 0 };
    let mut output = Vec::new();
    while let Some(n) = p.rest().find('<') {
        // Text outside top-level elements belongs to fragment.text or tails;
        // it does not contribute to direct child counts/tag/text projections.
        p.at += n;
        if output.len() == MAX_CHILDREN {
            return Err("HTML fragment child count exceeds 4096");
        }
        output.push(p.element(namespace)?);
    }
    Ok(output)
}

fn checked(source: &str, namespace: bool, pos: Pos) -> Vec<Element> {
    parse(source, namespace).unwrap_or_else(|message| fail(pos, &format!("html5lib subset HTML error: {message}")))
}

fn child(source: &str, namespace: bool, index: i128, pos: Pos) -> Element {
    let output = checked(source, namespace, pos);
    let count = output.len() as i128;
    let adjusted = if index < 0 { count + index } else { index };
    if adjusted < 0 || adjusted >= count {
        fail(pos, "IndexError: child index out of range");
    }
    // Only the requested element is moved out, and this index was range checked.
    output.into_iter().nth(adjusted as usize).unwrap()
}

pub fn tag(source: &str, namespace: bool, index: i128, pos: Pos) -> String {
    child(source, namespace, index, pos).tag
}

pub fn text(source: &str, namespace: bool, index: i128, pos: Pos) -> Option<String> {
    child(source, namespace, index, pos).text
}

pub fn len(source: &str, namespace: bool, pos: Pos) -> i128 {
    checked(source, namespace, pos).len() as i128
}
