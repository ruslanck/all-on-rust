// Bounded JMESPath field/index paths; independently parse and traverse literal
// data in native Rust. No interpreter, projections, functions or dynamic input.
use super::py_rt::{fail, Pos};

pub enum Node<'a> {
    Null,
    Bool(bool),
    Int(i128),
    Text(&'a str),
    Array(&'a [Node<'a>]),
    Object(&'a [(&'a str, Node<'a>)]),
}

fn identifier_start(c: u8) -> bool { c.is_ascii_alphabetic() || c == b'_' }
fn identifier_continue(c: u8) -> bool { identifier_start(c) || c.is_ascii_digit() }

fn find<'a>(path: &str, data: &'a Node<'a>, pos: Pos) -> Option<&'a Node<'a>> {
    let bytes = path.as_bytes();
    if bytes.is_empty() || bytes.len() > 256 || !path.is_ascii() {
        fail(pos, "jmespath path outside bounded ASCII field/index grammar");
    }
    let mut i = 0usize;
    let mut count = 0;
    let mut current = Some(data);
    while i < bytes.len() {
        count += 1;
        if count > 16 { fail(pos, "jmespath path exceeds 16 steps"); }
        let mut field = false;
        if i == 0 && bytes[i] != b'[' {
            field = true;
        } else if bytes[i] == b'.' {
            i += 1;
            field = true;
        }
        if field {
            if i == bytes.len() || !identifier_start(bytes[i]) {
                fail(pos, "jmespath invalid field step");
            }
            let start = i;
            i += 1;
            while i < bytes.len() && identifier_continue(bytes[i]) { i += 1; }
            let key = &path[start..i];
            current = match current {
                Some(Node::Object(fields)) => fields.iter().find(|(name, _)| *name == key).map(|(_, v)| v),
                _ => None,
            };
        } else {
            if bytes.get(i) != Some(&b'[') {
                fail(pos, "jmespath invalid field/index separator");
            }
            i += 1;
            let start = i;
            if bytes.get(i) == Some(&b'-') { i += 1; }
            let digits_start = i;
            while i < bytes.len() && bytes[i].is_ascii_digit() { i += 1; }
            if i == digits_start || (i - digits_start > 1 && bytes[digits_start] == b'0')
                || bytes.get(i) != Some(&b']') {
                fail(pos, "jmespath invalid canonical index step");
            }
            let n = path[start..i].parse::<i32>().unwrap_or_else(|_| fail(pos, "jmespath index outside signed i32"));
            i += 1;
            current = match current {
                Some(Node::Array(items)) => {
                    let n = i64::from(n);
                    let effective = if n < 0 { items.len() as i64 + n } else { n };
                    usize::try_from(effective).ok().and_then(|v| items.get(v))
                }
                _ => None,
            };
        }
    }
    current
}

pub fn search_int(path: &str, data: &Node<'_>, pos: Pos) -> i128 {
    match find(path, data, pos) {
        Some(Node::Int(n)) => *n,
        _ => fail(pos, "jmespath unexpected result type"),
    }
}
pub fn search_bool(path: &str, data: &Node<'_>, pos: Pos) -> bool {
    match find(path, data, pos) {
        Some(Node::Bool(b)) => *b,
        _ => fail(pos, "jmespath unexpected result type"),
    }
}
pub fn search_text(path: &str, data: &Node<'_>, pos: Pos) -> String {
    match find(path, data, pos) {
        Some(Node::Text(s)) => (*s).to_owned(),
        _ => fail(pos, "jmespath unexpected result type"),
    }
}
pub fn search_null(path: &str, data: &Node<'_>, pos: Pos) {
    match find(path, data, pos) {
        None | Some(Node::Null) => (),
        _ => fail(pos, "jmespath unexpected result type"),
    }
}
