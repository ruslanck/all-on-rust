// An in-memory TOML 1.0 subset. The compiler checks the lexical limits and
// proves every generated table subscript's result type. This embeds only Rust.
use super::py_rt::{fail, Pos};
use std::collections::{btree_map::Entry, BTreeMap};
use std::rc::Rc;

type Fields = BTreeMap<String, Value>;

#[derive(Clone)]
pub struct Table(Rc<Fields>);

enum Value {
    Bool(bool),
    Int(i128),
    Text(String),
    Table(Table),
}

impl Table {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    // A type or key mismatch can only occur if the compiler violates its
    // literal-schema invariant. These are not general Python dict methods.
    // Keep tree traversal out of caller IR: repeated chained accesses
    // otherwise trigger excessive LLVM inlining in large translated functions.
    #[inline(never)]
    pub fn table(&self, key: &str) -> Self {
        match self.0.get(key) {
            Some(Value::Table(value)) => value.clone(),
            _ => unreachable!("checked TOML table field"),
        }
    }
    #[inline(never)]
    pub fn int(&self, key: &str) -> i128 {
        match self.0.get(key) {
            Some(Value::Int(value)) => *value,
            _ => unreachable!("checked TOML integer field"),
        }
    }
    #[inline(never)]
    pub fn boolean(&self, key: &str) -> bool {
        match self.0.get(key) {
            Some(Value::Bool(value)) => *value,
            _ => unreachable!("checked TOML boolean field"),
        }
    }
    #[inline(never)]
    pub fn string(&self, key: &str) -> String {
        match self.0.get(key) {
            Some(Value::Text(value)) => value.clone(),
            _ => unreachable!("checked TOML text field"),
        }
    }

    pub(super) fn parse(source: &str) -> Result<Self, String> {
        if source.len() > 65536 {
            return Err(invalid());
        }
        let mut root = Fields::new();
        let mut groups = BTreeMap::<&str, Fields>::new();
        let mut current = None;
        for (index, row) in source.split_inclusive('\n').enumerate() {
            let line = row.strip_suffix("\r\n").or_else(|| row.strip_suffix('\n')).unwrap_or(row);
            if line.bytes().any(|b| b < 0x20 && b != b'\t' || b == 0x7f) {
                return Err(invalid());
            }
            let rest = skip_ws(line);
            if suffix(rest) { continue; }
            let diagnostic = |msg: &str, at: &str| {
                let coord = if at.is_empty() && !row.ends_with('\n') {
                    "end of document".to_owned()
                } else {
                    let col = line[..line.len() - at.len()].chars().count() + 1;
                    format!("line {}, column {col}", index + 1)
                };
                format!("tomllib.TOMLDecodeError: {msg} (at {coord})")
            };
            if let Some(after) = rest.strip_prefix('[') {
                let (name, close) = bare_key(skip_ws(after)).ok_or_else(invalid)?;
                let close = skip_ws(close);
                if !close.strip_prefix(']').is_some_and(suffix) { return Err(invalid()); }
                if root.contains_key(name) {
                    return Err(diagnostic("Cannot overwrite a value", close));
                }
                match groups.entry(name) {
                    Entry::Occupied(_) => {
                        return Err(diagnostic(&format!("Cannot declare ('{name}',) twice"), close));
                    }
                    Entry::Vacant(slot) => { slot.insert(Fields::new()); }
                }
                current = Some(name);
            } else {
                let (key, equals) = bare_key(rest).ok_or_else(invalid)?;
                let raw = skip_ws(skip_ws(equals).strip_prefix('=').ok_or_else(invalid)?);
                let (value, tail) = scalar(raw).ok_or_else(invalid)?;
                if !suffix(tail) { return Err(invalid()); }
                let fields = match current {
                    Some(name) => groups.get_mut(name).expect("current group was inserted"),
                    None => &mut root,
                };
                match fields.entry(key.to_owned()) {
                    Entry::Occupied(_) => return Err(diagnostic("Cannot overwrite a value", tail)),
                    Entry::Vacant(slot) => { slot.insert(value); }
                }
            }
        }
        for (name, data) in groups {
            root.insert(name.to_owned(), Value::Table(Table(Rc::new(data))));
        }
        Ok(Table(Rc::new(root)))
    }
}

fn invalid() -> String { "unsupported TOML document outside the checked grammar".into() }

fn skip_ws(value: &str) -> &str { value.trim_start_matches([' ', '\t']) }

fn suffix(value: &str) -> bool {
    let value = skip_ws(value);
    value.is_empty() || value.starts_with('#')
}

fn bare_key(input: &str) -> Option<(&str, &str)> {
    let n = input.bytes().take_while(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-')).count();
    (n != 0).then(|| input.split_at(n))
}

fn scalar(raw: &str) -> Option<(Value, &str)> {
    if matches!(raw.as_bytes().first(), Some(b'"' | b'\'')) {
        let (value, tail) = quoted(raw)?;
        return Some((Value::Text(value), tail));
    }
    let n = raw.find([' ', '\t', '#']).unwrap_or(raw.len());
    let (text, tail) = raw.split_at(n);
    let value = match text {
        "true" => Value::Bool(true),
        "false" => Value::Bool(false),
        _ => Value::Int(decimal(text)?),
    };
    Some((value, tail))
}

fn decimal(text: &str) -> Option<i128> {
    let body = text.strip_prefix(['+', '-']).unwrap_or(text);
    if body.len() > 1 && body.starts_with('0') { return None; }
    let mut before_digit = true;
    for b in body.bytes() {
        if b.is_ascii_digit() { before_digit = false; }
        else if b == b'_' && !before_digit { before_digit = true; }
        else { return None; }
    }
    if before_digit { return None; }
    text.replace('_', "").parse().ok()
}

fn quoted(raw: &str) -> Option<(String, &str)> {
    let quote = raw.chars().next()?;
    let tail = &raw[1..]; // caller established an ASCII quote
    let mut chars = tail.char_indices();
    let mut value = String::new();
    while let Some((index, c)) = chars.next() {
        if c == quote {
            return Some((value, &tail[index + 1..]));
        }
        if quote != '"' || c != '\\' {
            value.push(c);
            continue;
        }
        value.push(match chars.next()?.1 {
            'b' => '\u{8}',
            't' => '\t',
            'n' => '\n',
            'f' => '\u{c}',
            'r' => '\r',
            '"' => '"',
            '\\' => '\\',
            kind @ ('u' | 'U') => {
                let mut cp = 0u32;
                for _ in 0..if kind == 'u' { 4 } else { 8 } {
                    cp = (cp << 4) | chars.next()?.1.to_digit(16)?;
                }
                char::from_u32(cp)?
            }
            _ => return None,
        });
    }
    None
}

pub fn loads(source: &str, pos: Pos) -> Table {
    Table::parse(source).unwrap_or_else(|err| fail(pos, &err))
}
