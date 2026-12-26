// A tightly bounded CSS selector-list specificity counter.
// No selector matching, dynamic canonicalization, namespace lookup, escaping,
// attribute/pseudo/combinator parsing, callbacks or external input/output.
use super::py_rt::{fail, Pos};
use std::fmt;

const MAX_BYTES: usize = 4096;
const MAX_SELECTORS: usize = 64;
const MAX_SUFFIXES: usize = 64;
const MAX_NAME: usize = 128;

#[derive(Clone, Copy, Debug)]
pub struct Specificity(pub i128, pub i128, pub i128);

impl Specificity {
    pub fn len(&self) -> i128 {
        3
    }
    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if index < isize::MIN as i128 || index > isize::MAX as i128 {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        match index {
            0 | -3 => self.0,
            1 | -2 => self.1,
            2 | -1 => self.2,
            _ => fail(pos, "IndexError: tuple index out of range"),
        }
    }
}

impl fmt::Display for Specificity {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(out, "({}, {}, {})", self.0, self.1, self.2)
    }
}

type Result<T> = std::result::Result<T, &'static str>;

struct Parser<'a> {
    input: &'a [u8],
    at: usize,
}

fn name_start(ch: u8) -> bool {
    ch.is_ascii_alphabetic() || ch == b'_'
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        self.input.get(self.at).copied()
    }
    fn eat(&mut self, token: u8) -> bool {
        if self.peek() == Some(token) {
            self.at += 1;
            true
        } else {
            false
        }
    }
    fn whitespace(&mut self) {
        while self.peek().is_some_and(|c| matches!(c, b' ' | b'\t' | b'\r' | b'\n' | b'\x0c')) {
            self.at += 1;
        }
    }
    fn name(&mut self) -> Result<()> {
        if !self.peek().is_some_and(name_start) {
            return Err("expected restricted ASCII identifier");
        }
        let start = self.at;
        self.at += 1;
        while self.peek().is_some_and(|c| name_start(c) || c.is_ascii_digit() || c == b'-') {
            self.at += 1;
        }
        if self.at - start > MAX_NAME {
            return Err("CSS identifier exceeds 128 bytes");
        }
        Ok(())
    }
    fn compound(&mut self) -> Result<Specificity> {
        let mut type_count = 0;
        let has_base = if self.eat(b'*') {
            true
        } else if self.peek().is_some_and(name_start) {
            self.name()?;
            type_count = 1;
            true
        } else {
            false
        };
        let mut ids = 0;
        let mut classes = 0;
        while let Some(mark @ (b'#' | b'.')) = self.peek() {
            if ids + classes == MAX_SUFFIXES as i128 {
                return Err("CSS compound exceeds 64 suffixes");
            }
            self.at += 1;
            self.name()?;
            if mark == b'#' {
                ids += 1;
            } else {
                classes += 1;
            }
        }
        if !has_base && ids == 0 && classes == 0 {
            return Err("empty or unsupported CSS compound");
        }
        Ok(Specificity(ids, classes, type_count))
    }
}

pub fn parse(source: &str) -> Result<Vec<Specificity>> {
    if source.is_empty() || source.len() > MAX_BYTES || !source.is_ascii() {
        return Err("CSS source must be ASCII of 1..4096 bytes");
    }
    // Explicit no CSS escaping/comments, no arbitrary lexical reconstruction.
    if source.contains('\\') || source.contains("/*") {
        return Err("CSS escapes and comments are unsupported");
    }
    let mut p = Parser { input: source.as_bytes(), at: 0 };
    let mut output = Vec::new();
    p.whitespace();
    loop {
        if output.len() == MAX_SELECTORS {
            return Err("CSS selector list exceeds 64 compounds");
        }
        output.push(p.compound()?);
        p.whitespace();
        if p.peek().is_none() {
            return Ok(output);
        }
        if !p.eat(b',') {
            return Err("expected comma or end of CSS selector list");
        }
        p.whitespace();
    }
}

fn checked(source: &str, pos: Pos) -> Vec<Specificity> {
    parse(source).unwrap_or_else(|message| fail(pos, &format!("cssselect2 subset CSS error: {message}")))
}

pub fn specificity(source: &str, index: i128, pos: Pos) -> Specificity {
    let list = checked(source, pos);
    let len = list.len() as i128;
    let adjusted = if index < 0 { len + index } else { index };
    if adjusted < 0 || adjusted >= len {
        fail(pos, "IndexError: list index out of range");
    }
    list[adjusted as usize]
}

pub fn len(source: &str, pos: Pos) -> i128 {
    checked(source, pos).len() as i128
}
