// Restricted reStructuredText title projection. No Docutils engine,
// directives, imports, raw markup, document settings or I/O at runtime.
use super::py_rt::{fail, Pos};
fn letter_or_digit(c: char) -> bool {
    c.is_ascii_alphanumeric() || matches!(c, 'А'..='Я' | 'а'..='я' | 'Ё' | 'ё')
}
pub fn parse(source: &str, html_title: bool) -> Result<String, &'static str> {
    if source.is_empty() || source.len() > 4096 {
        return Err("source requires 1..4096 UTF-8 bytes");
    }
    let normalized = source.replace("\r\n", "\n").replace('\r', "\n");
    let text = normalized.strip_suffix('\n').unwrap_or(&normalized);
    let Some((title, underline)) = text.split_once('\n') else {
        return Err("expected two lines: title and underline");
    };
    let count = title.chars().count();
    if !(1..=512).contains(&count) || !title.chars().next().is_some_and(letter_or_digit)
        || !title.chars().next_back().is_some_and(letter_or_digit) {
        return Err("title requires 1..512 characters and alphanumeric ends");
    }
    if title.to_ascii_lowercase().contains("www.") || !title.chars().all(|c|
        letter_or_digit(c) || matches!(c, ' ' | ',' | '.' | '!' | '?' | '\'' | '"' | '(' | ')' | '+' | '-' | '=' | '&')) {
        return Err("inline markup, URLs and unsupported characters are excluded");
    }
    if !(count..=512).contains(&underline.len()) || !(underline.bytes().all(|b| b == b'=') || underline.bytes().all(|b| b == b'-')) {
        return Err("underline requires uniform = or - at least the title character count and at most 512");
    }
    let mut output = String::new();
    if html_title { output.push_str("<h1 class=\"title\">"); }
    for c in title.chars() {
        match c {
            '&' => output.push_str("&amp;"),
            '"' => output.push_str("&quot;"),
            _ => output.push(c),
        }
    }
    if html_title { output.push_str("</h1>\n"); }
    Ok(output)
}
pub fn render(source: &str, html_title: bool, pos: Pos) -> String {
    parse(source, html_title).unwrap_or_else(|message| fail(pos,&format!("Docutils subset title error: {message}")))
}
