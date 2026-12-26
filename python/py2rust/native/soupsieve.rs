// A bounded, balanced ordinary HTML subset, not a general HTML or CSS engine.
// No entity resolution, callbacks, network, filesystem or evaluation.
use super::py_rt::{fail, Pos};
use std::collections::BTreeSet;

const TAGS: &[&str] = &["div","span","section","article","main","p","b","i","em","strong",
                        "ul","ol","li","h1","h2","h3","h4","h5","h6","a"];
const MAX_BYTES: usize = 65_536;
const MAX_TAGS: usize = 4096;
const MAX_DEPTH: usize = 32;
const MAX_ATTRS: usize = 32;

pub struct Selection(Vec<String>);
impl Selection {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at_text(&self, index: i128, pos: Pos) -> String {
        let n = self.len();
        let k = if index < 0 { n.checked_add(index) } else { Some(index) };
        let idx = k.and_then(|k| usize::try_from(k).ok());
        idx.and_then(|i| self.0.get(i)).cloned().unwrap_or_else(||
            fail(pos, "soupsieve restricted HTML selection index out of range"))
    }
}
fn ws(b: u8) -> bool { matches!(b, b' ' | b'\t' | b'\n' | b'\r' | 0x0c) }
fn attr_name(b: u8) -> bool { b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b,b'_'|b'-') }
fn valid_class(s: &str) -> bool {
    let b=s.as_bytes();
    !b.is_empty() && b.len() <= 64 &&
      (b[0].is_ascii_alphabetic() || b[0]==b'_') &&
      b[1..].iter().all(|c| c.is_ascii_alphanumeric() || matches!(c,b'_'|b'-'))
}
type Err = &'static str;
struct Parser<'a> {
    source: &'a str,
    at: usize,
    tags: usize,
    open: Vec<(&'a str, Option<usize>)>,
    matches: Vec<String>,
    wanted_tag: &'a str,
    wanted_class: &'a str,
}
impl<'a> Parser<'a> {
    fn rest(&self) -> &'a str { &self.source[self.at..] }
    fn skip_space(&mut self) -> bool {
        let n = self.rest().bytes().take_while(|b| ws(*b)).count();
        self.at += n; n>0
    }
    fn eat(&mut self, s: &str) -> bool {
        if self.rest().starts_with(s) { self.at += s.len(); true } else { false }
    }
    fn name(&mut self) -> Result<&'a str, Err> {
        let b = self.rest().as_bytes();
        if b.first().is_none_or(|b| !b.is_ascii_lowercase()) { return Err("expected lowercase ASCII name"); }
        let n = b.iter().take_while(|b| attr_name(**b)).count();
        if n>64 { return Err("HTML name exceeds 64 bytes"); }
        let s=&self.rest()[..n]; self.at+=n; Ok(s)
    }
    fn quoted(&mut self) -> Result<&'a str, Err> {
        let q = match self.rest().as_bytes().first() {
            Some(b'\'') => '\'',
            Some(b'"') => '"',
            _ => return Err("quoted HTML attribute required"),
        };
        self.at+=1;
        let end=self.rest().find(q).ok_or("unterminated HTML attribute")?;
        let v=&self.rest()[..end];
        if v.contains('<') { return Err("literal '<' in attribute rejected"); }
        self.at+=end+1; Ok(v)
    }
    fn text(&mut self) {
        let length=self.rest().find('<').unwrap_or(self.rest().len());
        let data=&self.rest()[..length];self.at+=length;
        if data.is_empty() { return; }
        // BeautifulSoup html.parser collapses entirely ASCII-whitespace
        // text runs unless in a whitespace-preserving tag (none admitted).
        let v = if data.bytes().all(ws) { if data.contains('\n') {"\n"} else {" "} } else {data};
        for (_,slot) in &self.open {
            if let Some(i)=slot { self.matches[*i].push_str(v); }
        }
    }
    fn parse(mut self) -> Result<Selection, Err> {
        while self.at < self.source.len() {
            if self.eat("</") {
                let name=self.name()?;
                self.skip_space();
                if !self.eat(">") { return Err("malformed HTML end tag"); }
                if !self.open.pop().is_some_and(|(tag,_)| tag==name) {return Err("unbalanced HTML closing tag");}
            } else if self.eat("<") {
                let name=self.name()?;
                if !TAGS.contains(&name) {return Err("HTML tag outside restricted grammar");}
                self.tags+=1;
                if self.tags>MAX_TAGS || self.open.len()>=MAX_DEPTH {return Err("HTML node/depth limit exceeded");}
                let mut attrs=BTreeSet::new();
                let mut class_hit=false;
                loop {
                    let sep=self.skip_space();
                    if self.eat(">") {break;}
                    if !sep {return Err("expected whitespace between HTML attributes");}
                    let k=self.name()?;
                    if k=="xmlns" || attrs.len()>=MAX_ATTRS || !attrs.insert(k) {return Err("namespace, duplicate or excessive HTML attributes");}
                    self.skip_space();
                    if !self.eat("=") {return Err("attribute requires '='");}
                    self.skip_space();
                    let value=self.quoted()?;
                    if k=="class" {
                        // The remaining Unicode White_Space agrees with Python
                        // split() because ASCII U+001C-1F are outside this subset.
                        class_hit=value.split_whitespace().any(|c| c==self.wanted_class);
                    }
                }
                let match_index=if name==self.wanted_tag && class_hit {
                    let i=self.matches.len();self.matches.push(String::new());Some(i)
                } else {None};
                self.open.push((name,match_index));
            } else { self.text(); }
        }
        if !self.open.is_empty() {return Err("unclosed HTML elements");}
        Ok(Selection(self.matches))
    }
}
fn parse<'a>(source: &'a str, selector: &'a str) -> Result<Selection,Err> {
    if source.len()>MAX_BYTES {return Err("HTML exceeds 65536 UTF-8 bytes");}
    if source.contains('&') || source.chars().any(|c| c.is_ascii_control() && !matches!(c,'\t'|'\n'|'\r'|'\x0c')) {
        return Err("HTML reference or disallowed scalar rejected");
    }
    let (tag,class)=selector.split_once('.').ok_or("selector requires tag.class")?;
    if !TAGS.contains(&tag) || !valid_class(class) {return Err("selector outside restricted grammar");}
    Parser { source, at:0, tags:0, open:Vec::new(), matches:Vec::new(), wanted_tag:tag, wanted_class:class }.parse()
}
pub fn select(source:&str, selector:&str, pos:Pos)->Selection {
    parse(source,selector).unwrap_or_else(|e| fail(pos,&format!("soupsieve restricted HTML error: {e}")))
}
