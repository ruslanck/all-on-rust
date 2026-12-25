// Independent bounded Babel 2.19.0 format_decimal with explicit en_US.
use super::py_rt::{fail, Pos};

pub fn format_decimal(n: i128, pos: Pos) -> String {
    // Default CPython Decimal precision 28; the default pattern quantizes
    // to three fractional places. Exclude all larger magnitudes, even if
    // some round or normalize without an exception in Babel.
    const MAX: u128 = 9_999_999_999_999_999_999_999_999;
    let magnitude = n.unsigned_abs();
    if magnitude > MAX {
        fail(pos, "babel.numbers.format_decimal: magnitude exceeds subset limit 10**25-1");
    }
    let digits = magnitude.to_string();
    let mut out = String::with_capacity(digits.len() + digits.len() / 3 + 1);
    if n < 0 {
        out.push('-');
    }
    for (i, ch) in digits.bytes().enumerate() {
        if i != 0 && (digits.len()-i) % 3 == 0 {
            out.push(',');
        }
        out.push(char::from(ch));
    }
    out
}
