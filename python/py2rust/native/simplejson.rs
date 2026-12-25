// Restricted valid JSON literal decoder; validation and static result type are
// determined by the translator, parsing is performed in the native program.
fn trim(input: &str) -> &str {
    input.trim_matches(|c| matches!(c, ' ' | '\t' | '\r' | '\n'))
}
pub fn load_null(input: &str) {
    assert_eq!(trim(input), "null");
}
pub fn load_bool(input: &str) -> bool {
    match trim(input) { "true" => true, "false" => false, _ => unreachable!("validated JSON boolean") }
}
pub fn load_int(input: &str) -> i128 {
    trim(input).parse().expect("validated JSON integer")
}
pub fn load_int_list(input: &str) -> crate::py_rt::IntList {
    let source = trim(input);
    let body = trim(source.strip_prefix('[').and_then(|x| x.strip_suffix(']')).expect("validated JSON array"));
    let items = if body.is_empty() { Vec::new() } else { body.split(',').map(load_int).collect() };
    crate::py_rt::IntList::new(items)
}
fn hex_unit(chars: &mut std::str::Chars<'_>) -> u16 {
    (0..4).fold(0u16, |n, _| (n << 4) | chars.next().and_then(|c| c.to_digit(16)).expect("validated hex") as u16)
}
pub fn load_str(input: &str) -> String {
    let source = trim(input);
    let mut chars = source.strip_prefix('"').and_then(|x| x.strip_suffix('"')).expect("validated JSON string").chars();
    let mut out = String::new();
    while let Some(c) = chars.next() {
        if c != '\\' { out.push(c); continue; }
        let decoded = match chars.next().expect("validated JSON escape") {
            '"' => '"', '\\' => '\\', '/' => '/', 'b' => '\u{8}', 'f' => '\u{c}',
            'n' => '\n', 'r' => '\r', 't' => '\t',
            'u' => {
                let first = hex_unit(&mut chars);
                let cp = if (0xd800..=0xdbff).contains(&first) {
                    assert_eq!(chars.next(), Some('\\'));
                    assert_eq!(chars.next(), Some('u'));
                    let second = hex_unit(&mut chars);
                    assert!((0xdc00..=0xdfff).contains(&second));
                    0x10000 + ((u32::from(first) - 0xd800) << 10) + u32::from(second) - 0xdc00
                } else { u32::from(first) };
                char::from_u32(cp).expect("validated Unicode scalar")
            }
            _ => unreachable!("validated JSON escape"),
        };
        out.push(decoded);
    }
    out
}
