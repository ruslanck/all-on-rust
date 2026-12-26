// Restricted fixed-placeholder rendering. No template evaluation, loaders,
// attributes, calls, arbitrary syntax or external resources.
use super::py_rt::{fail, Pos};
const MAX_INPUT: usize = 65_536;
const MAX_OUTPUT: usize = 1_048_576;
const PLACEHOLDER: &str = "{{ name }}";

pub fn parse(template: &str, name: &str) -> Result<String, &'static str> {
    if template.len() > MAX_INPUT || name.len() > MAX_INPUT {
        return Err("template and name each require at most 65536 UTF-8 bytes");
    }
    if template.chars().any(|c| matches!(c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '<' | '>')) {
        return Err("control characters or raw HTML are unsupported");
    }
    let normalized = template.replace("\r\n", "\n").replace('\r', "\n");
    let source = normalized.strip_suffix('\n').unwrap_or(&normalized);
    let mut parts = source.split(PLACEHOLDER);
    let first = parts.next().unwrap();
    let mut plain_len = first.len();
    let mut count = 0usize;
    let valid = |s: &str| !s.contains(['{','}']);
    if !valid(first) { return Err("only exact {{ name }} placeholder syntax is supported"); }
    for part in parts {
        if !valid(part) { return Err("only exact {{ name }} placeholder syntax is supported"); }
        count += 1;
        if count > 256 { return Err("template exceeds 256 placeholders"); }
        plain_len += part.len();
    }
    let mut escaped = String::new();
    if count != 0 {
        for c in name.chars() {
            match c {
                '&' => escaped.push_str("&amp;"),
                '<' => escaped.push_str("&lt;"),
                '>' => escaped.push_str("&gt;"),
                '\'' => escaped.push_str("&#39;"),
                '"' => escaped.push_str("&#34;"),
                _ => escaped.push(c),
            }
        }
    }
    let length = plain_len + count * escaped.len();
    if length > MAX_OUTPUT { return Err("rendered output exceeds 1048576 UTF-8 bytes"); }
    let mut result = String::with_capacity(length);
    let mut parts = source.split(PLACEHOLDER);
    result.push_str(parts.next().unwrap());
    for part in parts {
        result.push_str(&escaped);
        result.push_str(part);
    }
    Ok(result)
}

pub fn render(template: &str, name: &str, pos: Pos) -> String {
    parse(template,name).unwrap_or_else(|message| fail(pos,&format!("Jinja2 subset template error: {message}")))
}
