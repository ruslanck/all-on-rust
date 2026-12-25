// Restricted ruamel.yaml 0.19.1 YAML 1.2 safe scalar loading, independently implemented.
// The converter statically classifies admitted literals; these native routines
// validate the same bounds and grammar, then return the corresponding Python type.
use super::py_rt::{fail, Pos};
fn bad(loc: Pos) -> ! { fail(loc, "ruamel.yaml scalar outside safe YAML 1.2 subset") }
fn bounded(s: &str, loc: Pos) {
    if !(1..=4096).contains(&s.len()) || !s.is_ascii() { bad(loc); }
}
pub fn load_boolean(s: &str, loc: Pos) -> bool {
    bounded(s, loc);
    match s { "true" | "True" | "TRUE" => true, "false" | "False" | "FALSE" => false, _ => bad(loc) }
}
pub fn load_null(s: &str, loc: Pos) {
    bounded(s, loc);
    if !matches!(s, "null" | "Null" | "NULL" | "~") { bad(loc); }
}
pub fn load_integer(s: &str, loc: Pos) -> i128 {
    bounded(s, loc);
    let digits = s.strip_prefix(['+', '-']).unwrap_or(s);
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) { bad(loc); }
    s.parse::<i128>().unwrap_or_else(|_| bad(loc))
}
pub fn load_string(s: &str, loc: Pos) -> String {
    bounded(s, loc);
    if !s.as_bytes()[0].is_ascii_alphabetic() || !s.as_bytes()[s.len()-1].is_ascii_alphabetic()
        || !s.bytes().all(|b| b.is_ascii_alphabetic() || b == b' ')
        || matches!(s, "true" | "True" | "TRUE" | "false" | "False" | "FALSE" | "null" | "Null" | "NULL") {
        bad(loc);
    }
    s.to_owned()
}
