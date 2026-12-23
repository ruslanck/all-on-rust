// CPython 3.12.16 lexical subset: one ASCII NAME = integer token.
// Pure Rust scanner; no Python runtime, evaluation, input streams or I/O.
// Coordinates are byte offsets, equivalent to Python columns for ASCII.
use std::fmt;

const ENDMARKER: i128 = 0;
const NAME: i128 = 1;
const NUMBER: i128 = 2;
const NEWLINE: i128 = 4;
const EQUAL: i128 = 22;
const OP: i128 = 55;

pub fn tok_name(kind: i128) -> String {
    name(kind).to_owned()
}

fn name(kind: i128) -> &'static str {
    match kind {
        ENDMARKER => "ENDMARKER",
        NAME => "NAME",
        NUMBER => "NUMBER",
        NEWLINE => "NEWLINE",
        EQUAL => "EQUAL",
        OP => "OP",
        _ => unreachable!("only the supported token kinds are exposed"),
    }
}

#[derive(Clone, Copy)]
pub struct Coord(usize, usize);

impl Coord {
    pub fn field(&self, index: usize) -> i128 {
        match index { 0 => self.0 as i128, 1 => self.1 as i128,
            _ => unreachable!("coordinate literal index checked at translation") }
    }
}

impl fmt::Display for Coord {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "({}, {})", self.0, self.1)
    }
}

#[derive(Clone)]
pub struct Token {
    kind: i128,
    text: String,
    start: Coord,
    end: Coord,
    line: std::rc::Rc<str>,
}

impl Token {
    pub fn kind(&self) -> i128 { self.kind }
    pub fn exact_type(&self) -> i128 { if self.kind == OP { EQUAL } else { self.kind } }
    pub fn string(&self) -> String { self.text.clone() }
    pub fn start(&self) -> Coord { self.start }
    pub fn end(&self) -> Coord { self.end }
    pub fn line(&self) -> String { self.line.to_string() }
}

// The validated grammar contains only ASCII letters/digits, underscores,
// equals, spaces, tabs, CR and LF. There are no quote or backslash characters.
fn repr_ascii(s: &str) -> String {
    let mut out = String::from("'");
    for b in s.bytes() {
        match b {
            b'\t' => out.push_str("\\t"),
            b'\r' => out.push_str("\\r"),
            b'\n' => out.push_str("\\n"),
            _ => out.push(char::from(b)),
        }
    }
    out.push('\'');
    out
}

impl fmt::Display for Token {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "TokenInfo(type={} ({}), string={}, start={}, end={}, line={})",
            self.kind, name(self.kind), repr_ascii(&self.text), self.start, self.end,
            repr_ascii(&self.line))
    }
}

fn name_start(b: u8) -> bool { b.is_ascii_alphabetic() || b == b'_' }
fn name_continue(b: u8) -> bool { name_start(b) || b.is_ascii_digit() }

fn digit(b: u8, base: u8) -> bool {
    match base {
        2 => matches!(b, b'0'..=b'1'), 8 => matches!(b, b'0'..=b'7'),
        10 => b.is_ascii_digit(), 16 => b.is_ascii_hexdigit(), _ => false,
    }
}

fn spaces(data: &[u8], p: &mut usize) {
    while matches!(data.get(*p), Some(b' ' | b'\t')) { *p += 1; }
}

pub fn generate(source: &str) -> Result<Vec<Token>, &'static str> {
    const ERR: &str = "unsupported tokenize assignment";
    let data = source.as_bytes();
    if data.is_empty() || data.len() > 4096 || !source.is_ascii() { return Err(ERR); }
    let mut p = 0;
    if !data.first().is_some_and(|b| name_start(*b)) { return Err(ERR); }
    while data.get(p).is_some_and(|b| name_continue(*b)) { p += 1; }
    let name_end = p;
    spaces(data, &mut p);
    let eq = p;
    if data.get(p) != Some(&b'=') { return Err(ERR); }
    p += 1;
    spaces(data, &mut p);
    let num = p;
    let base = match data.get(p..p.saturating_add(2)) {
        Some(b"0b" | b"0B") => 2,
        Some(b"0o" | b"0O") => 8,
        Some(b"0x" | b"0X") => 16,
        _ => 10,
    };
    if base != 10 {
        p += 2;
        if data.get(p) == Some(&b'_') { p += 1; }
    }
    if !data.get(p).is_some_and(|b| digit(*b, base)) { return Err(ERR); }
    p += 1;
    loop {
        if data.get(p).is_some_and(|b| digit(*b, base)) {
            p += 1;
        } else if data.get(p) == Some(&b'_') {
            p += 1;
            if !data.get(p).is_some_and(|b| digit(*b, base)) { return Err(ERR); }
            p += 1;
        } else { break; }
    }
    let num_end = p;
    spaces(data, &mut p);
    let newline = p;
    let suffix = data.get(p..).ok_or(ERR)?;
    if !matches!(suffix, b"" | b"\n" | b"\r\n") { return Err(ERR); }
    let line: std::rc::Rc<str> = std::rc::Rc::from(source);
    let token = |kind, a, b, text_end| Token {
        kind, text: source[a..text_end].to_owned(), start: Coord(1, a),
        end: Coord(1, b), line: line.clone(),
    };
    let n = data.len();
    Ok(vec![token(NAME, 0, name_end, name_end), token(OP, eq, eq+1, eq+1),
        token(NUMBER, num, num_end, num_end),
        token(NEWLINE, newline, if newline == n { n+1 } else { n }, n),
        Token { kind: ENDMARKER, text: String::new(), start: Coord(2, 0),
            end: Coord(2, 0), line: std::rc::Rc::from("") }])
}
