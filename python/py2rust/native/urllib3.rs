// Bounded ordinary HTTPS URI parser. No transport, DNS, credentials or runtime dependency.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy, Debug)]
pub enum Field { Scheme, Auth, Host, Port, Path, Query, Fragment, Url, RequestUri, Hostname, Netloc, Authority }

#[derive(Debug, PartialEq, Eq)]
pub enum Value { Text(String), Int(i128), None }

pub struct Url {
    host: String,
    port: Option<u16>,
    path: Option<String>,
    query: Option<String>,
    fragment: Option<String>,
}

fn normalize_component(s: &str, query_or_fragment: bool) -> Option<String> {
    let bs = s.as_bytes();
    let mut out = String::with_capacity(bs.len());
    let mut i = 0;
    while i < bs.len() {
        let c = bs[i];
        if c == b'%' {
            let a = *bs.get(i+1)?;
            let b = *bs.get(i+2)?;
            if !a.is_ascii_hexdigit() || !b.is_ascii_hexdigit() { return None; }
            out.push('%');
            out.push(a.to_ascii_uppercase() as char);
            out.push(b.to_ascii_uppercase() as char);
            i += 3;
        } else {
            if !(c.is_ascii_alphanumeric() || b"-._~!$&'()*+,;=:@/".contains(&c) ||
                 (query_or_fragment && c == b'?')) { return None; }
            out.push(c as char);
            i += 1;
        }
    }
    Some(out)
}

// Raw dot segments are handled before interpreting percent-escapes.
// The validated canonical component retains '%' literally, so escaped dots
// are never mistaken for raw dot segments.
fn normalize_path(s: &str) -> String {
    let mut segments = Vec::new();
    for piece in s.split('/') {
        match piece {
            "." => {},
            ".." => { segments.pop(); },
            _ => segments.push(piece),
        }
    }
    if s.starts_with('/') && segments.first().is_none_or(|v| !v.is_empty()) {
        segments.insert(0, "");
    }
    if s.ends_with("/.") || s.ends_with("/..") {
        segments.push("");
    }
    segments.join("/")
}

pub fn parse(input: &str) -> Option<Url> {
    if input.len() > 2048 || !input.is_ascii() ||
       !input.get(..8)?.eq_ignore_ascii_case("https://") { return None; }
    let rest = &input[8..];
    let (main, fragment) = match rest.split_once('#') {
        Some((main, f)) => (main, Some(normalize_component(f, true)?)),
        None => (rest, None),
    };
    let (main, query) = match main.split_once('?') {
        Some((main, q)) => (main, Some(normalize_component(q, true)?)),
        None => (main, None),
    };
    let (authority, path) = match main.split_once('/') {
        Some((main, p)) => (main, normalize_path(&normalize_component(&format!("/{p}"), false)?)),
        None => (main, String::new()),
    };
    let (host, port) = match authority.split_once(':') {
        Some((h, p)) => {
            if p.is_empty() || p.len() > 8 || !p.bytes().all(|b| b.is_ascii_digit()) { return None; }
            (h, Some(p.parse::<u16>().ok()?))
        },
        None => (authority, None),
    };
    if host.len() > 253 { return None; }
    let labels: Vec<&str> = host.split('.').collect();
    if labels.len() < 2 || !labels.last()?.as_bytes().first()?.is_ascii_alphabetic() { return None; }
    for label in labels {
        let b = label.as_bytes();
        if b.len() > 63 || !b.first()?.is_ascii_alphanumeric() ||
           !b.last()?.is_ascii_alphanumeric() ||
           !b.iter().all(|c| c.is_ascii_alphanumeric() || *c == b'-') ||
           label.get(..4).is_some_and(|s| s.eq_ignore_ascii_case("xn--")) { return None; }
    }
    let path = if path.is_empty() && query.is_none() && fragment.is_none() { None } else { Some(path) };
    Some(Url { host: host.to_ascii_lowercase(), port, path, query, fragment })
}

impl Url {
    fn netloc(&self) -> String {
        let mut out = self.host.clone();
        if let Some(port) = self.port {
            out.push(':');
            out.push_str(&port.to_string());
        }
        out
    }

    fn append_query(&self, out: &mut String) {
        if let Some(query) = &self.query {
            out.push('?');
            out.push_str(query);
        }
    }

    fn url(&self) -> String {
        let mut out = String::from("https://");
        out.push_str(&self.netloc());
        if let Some(path) = &self.path { out.push_str(path); }
        self.append_query(&mut out);
        if let Some(fragment) = &self.fragment {
            out.push('#');
            out.push_str(fragment);
        }
        out
    }

    fn request_uri(&self) -> String {
        let mut out = self.path.as_deref().filter(|s| !s.is_empty()).unwrap_or("/").to_string();
        self.append_query(&mut out);
        out
    }

    pub fn projection(&self, field: Field) -> Value {
        fn option(s: &Option<String>) -> Value {
            match s { Some(v) => Value::Text(v.clone()), None => Value::None }
        }
        match field {
            Field::Scheme => Value::Text(String::from("https")),
            Field::Auth => Value::None,
            Field::Host | Field::Hostname => Value::Text(self.host.clone()),
            Field::Port => self.port.map(|p| Value::Int(i128::from(p))).unwrap_or(Value::None),
            Field::Path => option(&self.path),
            Field::Query => option(&self.query),
            Field::Fragment => option(&self.fragment),
            Field::Url => Value::Text(self.url()),
            Field::RequestUri => Value::Text(self.request_uri()),
            Field::Netloc | Field::Authority => Value::Text(self.netloc()),
        }
    }
}

fn projection(input: &str, field: Field, pos: Pos) -> Value {
    parse(input).unwrap_or_else(|| fail(pos, "urllib3 requires bounded ordinary HTTPS URI")).projection(field)
}

pub fn project_str(input: &str, field: Field, pos: Pos) -> String {
    match projection(input, field, pos) {
        Value::Text(s) => s,
        _ => fail(pos, "urllib3 field is not a string"),
    }
}

pub fn project_int(input: &str, field: Field, pos: Pos) -> i128 {
    match projection(input, field, pos) {
        Value::Int(n) => n,
        _ => fail(pos, "urllib3 field is not an integer"),
    }
}

pub fn project_none(input: &str, field: Field, pos: Pos) {
    if projection(input, field, pos) != Value::None {
        fail(pos, "urllib3 field is not None");
    }
}
