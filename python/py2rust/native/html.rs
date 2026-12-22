// Match the five substitutions of CPython 3.12 html.escape in one pass.
// Only input characters are classified: ampersands emitted here are not
// processed again, but an existing sequence such as "&lt;" is ordinary text.
#[inline(never)]
pub fn escape(text: &str, quote: bool) -> String {
    let mut output = String::with_capacity(text.len());
    for character in text.chars() {
        match character {
            '&' => output.push_str("&amp;"),
            '<' => output.push_str("&lt;"),
            '>' => output.push_str("&gt;"),
            '"' if quote => output.push_str("&quot;"),
            '\'' if quote => output.push_str("&#x27;"),
            other => output.push(other),
        }
    }
    output
}
