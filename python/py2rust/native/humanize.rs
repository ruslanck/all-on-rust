// Independently authored decimal grouping for nonnegative signed-i128 ints.
// humanize 4.17.0 is a reference-only oracle, not included Rust source/data.
use super::py_rt::{fail, Pos};

pub fn intcomma_value(n: i128) -> Option<String> {
    if n < 0 { return None; }
    let digits = n.to_string();
    let mut out = String::with_capacity(digits.len() + (digits.len()-1)/3);
    for (i, digit) in digits.bytes().enumerate() {
        if i != 0 && (digits.len()-i) % 3 == 0 {
            out.push(',');
        }
        out.push(digit as char);
    }
    Some(out)
}

pub fn intcomma(n: i128, pos: Pos) -> String {
    intcomma_value(n).unwrap_or_else(|| fail(pos, "ValueError: outside supported humanize nonnegative intcomma subset"))
}
