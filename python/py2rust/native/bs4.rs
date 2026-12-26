// A strictly bounded HTML literal grammar for the immediate title lookup.
// No DOM, script, input service, resource loading, general parser or callbacks.
use super::py_rt::{fail, Pos};

const CAP: usize = 4096;
fn space(c: char) -> bool { matches!(c, ' ' | '\t' | '\r' | '\n' | '\u{c}') }
fn allowed(c: char) -> bool { space(c) || (c >= ' ' && c != '\u{7f}') }

struct Parser<'a> {
    rest: &'a str,
    pos: Pos,
}
impl<'a> Parser<'a> {
    fn bad<T>(&self) -> T { fail(self.pos, "bs4 HTML outside bounded title grammar") }
    fn skip(&mut self) { self.rest = self.rest.trim_start_matches(space); }
    fn tag(&mut self, tag: &str, close: bool) -> bool {
        let start = if close { "</" } else { "<" };
        let Some(r) = self.rest.strip_prefix(start) else { return false; };
        let Some(name) = r.get(..tag.len()) else { return false; };
        if !name.eq_ignore_ascii_case(tag) { return false; }
        let tail = r[tag.len()..].trim_start_matches(space);
        let Some(tail) = tail.strip_prefix('>') else { return false; };
        self.rest = tail;
        true
    }
    fn expect(&mut self, tag: &str, close: bool) {
        if !self.tag(tag, close) { self.bad::<()>(); }
    }
    fn content(&mut self, name: &str) -> String {
        let Some(end) = self.rest.find('<') else { return self.bad(); };
        let mut raw = &self.rest[..end];
        let mut out = String::new();
        while !raw.is_empty() {
            if raw.starts_with('&') {
                let Some((encoded, ch)) = [("&amp;",'&'),("&lt;",'<'),("&gt;",'>'),("&quot;",'"'),("&apos;",'\''),("&nbsp;",'\u{a0}')]
                    .into_iter().find(|(e,_)| raw.starts_with(e)) else { return self.bad(); };
                out.push(ch);
                raw = &raw[encoded.len()..];
            } else {
                let ch = raw.chars().next().unwrap();
                out.push(ch);
                raw = &raw[ch.len_utf8()..];
            }
        }
        self.rest = &self.rest[end..];
        self.expect(name, true);
        out
    }
}
pub fn title_text(source: &str, pos: Pos) -> String {
    if source.len() > CAP || !source.chars().all(allowed) {
        fail(pos, "bs4 HTML outside size/character limits");
    }
    let mut p = Parser { rest: source, pos };
    p.skip();
    let wrapped = p.tag("html", false);
    if wrapped {
        p.skip();
        p.expect("head", false);
        p.skip();
    }
    p.expect("title", false);
    let text = p.content("title");
    p.skip();
    if wrapped {
        p.expect("head", true);
        p.skip();
        if p.tag("body", false) {
            let _ = p.content("body");
            p.skip();
        }
        p.expect("html", true);
        p.skip();
    }
    if !p.rest.is_empty() { return p.bad(); }
    if !text.is_empty() && text.chars().all(space) {
        if text.contains('\n') { "\n".to_owned() } else { " ".to_owned() }
    } else {
        text
    }
}
