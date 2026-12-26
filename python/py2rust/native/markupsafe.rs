// Bounded immutable string produced exclusively by the five reference escapes.
use super::py_rt;
#[derive(Clone)]
pub struct Markup(String);

impl Markup {
    pub fn text(&self) -> String { self.0.clone() }
    pub fn len(&self) -> i128 { self.0.chars().count() as i128 }
    pub fn truth(&self) -> bool { !self.0.is_empty() }
}

pub fn escape(s: String, pos: py_rt::Pos) -> Markup {
    if s.len() > 4096 {
        py_rt::fail(pos, "markupsafe.escape requires str <=4096 UTF-8 bytes");
    }
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '\'' => out.push_str("&#39;"),
            '"' => out.push_str("&#34;"),
            _ => out.push(c),
        }
    }
    Markup(out)
}
