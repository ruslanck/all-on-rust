// A deliberately small CommonMark heading/list renderer. No parser hooks,
// HTML markup, links, URLs, entities, code, inline emphasis, nesting, or I/O.
// Validate the entire literal document before returning any HTML.
use super::py_rt::{fail, Pos};
use std::fmt::Write;

const MAX_BYTES: usize = 65_536;
const MAX_LINES: usize = 512;
const MAX_BODY_BYTES: usize = 4096;

type Result<T> = std::result::Result<T, &'static str>;

#[derive(Clone, Copy, PartialEq, Eq)]
enum Style {
    Bullet(u8),
    Ordered(u8),
}
enum Block<'a> {
    Heading { level: usize, body: &'a str },
    List { style: Style, start: u32, items: Vec<&'a str>, loose: bool },
}

fn scalar_text(ch: char) -> bool {
    matches!(ch, '\u{a0}'..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}')
        && !ch.is_whitespace()
}

fn validate_body(body: &str, list_item: bool) -> Result<()> {
    if body.is_empty() || body.len() > MAX_BODY_BYTES {
        return Err("body requires 1..4096 UTF-8 bytes");
    }
    let first = body.chars().next().unwrap();
    if !(first.is_ascii_alphanumeric() || scalar_text(first)) || body.ends_with(' ') {
        return Err("body requires a plain initial character and no outer spaces");
    }
    if body.to_ascii_lowercase().contains("www.") {
        return Err("URL syntax is unsupported");
    }
    let b = body.as_bytes();
    for (i, ch) in body.char_indices() {
        let allowed = ch.is_ascii_alphanumeric()
            || matches!(ch, ' ' | ',' | '.' | '!' | '?' | ':' | ';' | '\'' | '"' | '-' | '+' | '=' | '(' | ')' | '>')
            || (ch == '&' && i > 0 && b[i - 1] == b' ' && b.get(i + 1) == Some(&b' '))
            || scalar_text(ch);
        if !allowed {
            return Err("inline markup, entities, URL syntax or unsupported text character");
        }
    }
    if list_item {
        let n = b.iter().take_while(|c| c.is_ascii_digit()).count();
        if (1..=9).contains(&n) && matches!(b.get(n), Some(b'.' | b')'))
            && matches!(b.get(n + 1), None | Some(b' ')) {
            return Err("nested ordered list marker is unsupported");
        }
    }
    Ok(())
}

fn heading(line: &str) -> Result<(usize, &str)> {
    let count = line.bytes().take_while(|&b| b == b'#').count();
    if !(1..=6).contains(&count) || line.as_bytes().get(count) != Some(&b' ') {
        return Err("ATX heading requires 1..6 # followed by one space and plain text");
    }
    let body = &line[count + 1..];
    validate_body(body, false)?;
    Ok((count, body))
}

fn list_item(line: &str) -> Result<(Style, u32, &str)> {
    let b = line.as_bytes();
    if let Some(&mark @ (b'-' | b'+' | b'*')) = b.first() {
        if b.get(1) != Some(&b' ') {
            return Err("unordered item requires a marker followed by one space");
        }
        let body = &line[2..];
        validate_body(body, true)?;
        return Ok((Style::Bullet(mark), 1, body));
    }
    let count = b.iter().take_while(|c| c.is_ascii_digit()).count();
    if !(1..=9).contains(&count) || (count > 1 && b[0] == b'0') {
        return Err("expected heading or canonical ordered/unordered item");
    }
    let Some(&mark @ (b'.' | b')')) = b.get(count) else {
        return Err("ordered item requires . or ) delimiter");
    };
    if b.get(count + 1) != Some(&b' ') {
        return Err("ordered item requires one space after delimiter");
    }
    let start = line[..count].parse::<u32>().map_err(|_| "invalid list number")?;
    let body = &line[count + 2..];
    validate_body(body, true)?;
    Ok((Style::Ordered(mark), start, body))
}

fn escaped(output: &mut String, text: &str) {
    for ch in text.chars() {
        match ch {
            '&' => output.push_str("&amp;"),
            '>' => output.push_str("&gt;"),
            '"' => output.push_str("&quot;"),
            _ => output.push(ch),
        }
    }
}

pub fn parse(source: &str) -> Result<String> {
    if source.is_empty() || source.len() > MAX_BYTES {
        return Err("source requires 1..65536 UTF-8 bytes");
    }
    // Raw control characters and non-XML Unicode scalar values are excluded.
    if !source.chars().all(|c| matches!(c, '\r' | '\n' | '\u{20}'..='\u{7e}') || scalar_text(c)) {
        return Err("unsupported Markdown character");
    }
    let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
    let mut blocks: Vec<Block<'_>> = Vec::new();
    let mut gap = false;
    for (i, line) in normalized.split_terminator('\n').enumerate() {
        if i >= MAX_LINES {
            return Err("Markdown document exceeds 512 lines");
        }
        if line.bytes().all(|b| b == b' ') {
            gap = true;
            continue;
        }
        if line.starts_with('#') {
            let (level, body) = heading(line)?;
            blocks.push(Block::Heading { level, body });
        } else {
            let (style, start, body) = list_item(line)?;
            if let Some(Block::List { style: prior_style, items, loose, .. }) = blocks.last_mut() {
                if *prior_style == style {
                    if gap {
                        *loose = true;
                    }
                    items.push(body);
                } else {
                    if !gap {
                        return Err("different list styles require a blank separator or heading");
                    }
                    blocks.push(Block::List { style, start, items: vec![body], loose: false });
                }
            } else {
                blocks.push(Block::List { style, start, items: vec![body], loose: false });
            }
        }
        gap = false;
    }
    if blocks.is_empty() {
        return Err("document requires a heading or list item");
    }
    let mut output = String::new();
    for block in blocks {
        match block {
            Block::Heading { level, body } => {
                let _ = write!(output, "<h{level}>");
                escaped(&mut output, body);
                let _ = writeln!(output, "</h{level}>");
            }
            Block::List { style, start, items, loose } => {
                let tag = match style {
                    Style::Bullet(_) => { output.push_str("<ul>\n"); "ul" }
                    Style::Ordered(_) => {
                        if start == 1 { output.push_str("<ol>\n"); }
                        else { let _ = writeln!(output, "<ol start=\"{start}\">"); }
                        "ol"
                    }
                };
                for body in items {
                    if loose {
                        output.push_str("<li>\n<p>");
                        escaped(&mut output, body);
                        output.push_str("</p>\n</li>\n");
                    } else {
                        output.push_str("<li>");
                        escaped(&mut output, body);
                        output.push_str("</li>\n");
                    }
                }
                let _ = writeln!(output, "</{tag}>");
            }
        }
    }
    Ok(output)
}

pub fn render(source: &str, pos: Pos) -> String {
    parse(source).unwrap_or_else(|message| fail(pos, &format!("markdown-it-py subset Markdown error: {message}")))
}
