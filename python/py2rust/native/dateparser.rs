// Independently implemented bounded dateparser 1.5.1 absolute-date projection.
// Valid Gregorian dates only; no clock, locale, relative dates or Python runtime.
use super::py_rt::{fail, Pos};

const MONTH_LEN: [u32; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

fn unsupported(pos: Pos) -> ! {
    fail(pos, "dateparser: expected a valid Gregorian ASCII YYYY-MM-DD in supported subset")
}
fn numeric(slice: &[u8], pos: Pos) -> u32 {
    if slice.iter().any(|b| !b.is_ascii_digit()) {
        unsupported(pos);
    }
    slice.iter().fold(0, |acc, b| acc * 10 + u32::from(*b - b'0'))
}

pub fn isoformat(text: String, pos: Pos) -> String {
    let b = text.as_bytes();
    if b.len() != 10 || !text.is_ascii() || b[4] != b'-' || b[7] != b'-' {
        unsupported(pos);
    }
    let y = numeric(&b[..4], pos);
    let m = numeric(&b[5..7], pos);
    let d = numeric(&b[8..], pos);
    if y == 0 || m == 0 || m > 12 {
        unsupported(pos);
    }
    let leap = y % 4 == 0 && (y % 100 != 0 || y % 400 == 0);
    let limit = MONTH_LEN[(m - 1) as usize] + u32::from(m == 2 && leap);
    if d == 0 || d > limit {
        unsupported(pos);
    }
    format!("{y:04}-{m:02}-{d:02}T00:00:00")
}
