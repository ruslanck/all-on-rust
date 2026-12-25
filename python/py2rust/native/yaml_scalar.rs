// Independent bounded YAML 1.1 scalar subset, verified against PyYAML 6.0.5.
// All loads receive a statically validated ASCII literal; no general YAML parser.
fn body(text: &str) -> &str {
    text.strip_suffix("\n...\n").or_else(|| text.strip_suffix('\n')).unwrap_or(text)
}

pub fn load_int(text: &str) -> i128 {
    body(text).parse::<i128>().expect("validated YAML decimal scalar")
}

pub fn load_bool(text: &str) -> bool {
    match body(text) {
        "true" | "True" | "TRUE" | "yes" | "Yes" | "YES" | "on" | "On" | "ON" => true,
        "false" | "False" | "FALSE" | "no" | "No" | "NO" | "off" | "Off" | "OFF" => false,
        _ => unreachable!("validated YAML boolean scalar"),
    }
}

pub fn dump_int(value: i128) -> String {
    format!("{value}\n...\n")
}

pub fn dump_bool(value: bool) -> String {
    format!("{value}\n...\n")
}
