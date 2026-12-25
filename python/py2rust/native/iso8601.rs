// Independent bounded ISO UTC timestamp projection, no clock, zone database,
// decimal context, external data or Python runtime.
use super::py_rt::{fail, Pos};

fn subset_error(pos: Pos) -> ! {
    fail(pos, "iso8601: expected ASCII YYYY-MM-DDTHH:MM:SS[.fraction 1..6 digits](Z|+00:00) in supported subset")
}
fn numeric(bytes: &[u8], pos: Pos) -> u32 {
    if bytes.is_empty() || !bytes.iter().all(u8::is_ascii_digit) { subset_error(pos); }
    bytes.iter().fold(0, |acc, &b| acc * 10 + u32::from(b - b'0'))
}
fn month_length(y: u32, m: u32) -> u32 {
    match m {
        2 if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}
pub fn isoformat(text: String, pos: Pos) -> String {
    if !(20..=32).contains(&text.len()) || !text.is_ascii() { subset_error(pos); }
    let b = text.as_bytes();
    let end = if b.ends_with(b"Z") { b.len()-1 }
        else if b.ends_with(b"+00:00") { b.len()-6 }
        else { subset_error(pos) };
    if end < 19 || b[4] != b'-' || b[7] != b'-' || b[10] != b'T' || b[13] != b':' || b[16] != b':' {
        subset_error(pos);
    }
    let y = numeric(&b[..4], pos);
    let m = numeric(&b[5..7], pos);
    let d = numeric(&b[8..10], pos);
    let h = numeric(&b[11..13], pos);
    let min = numeric(&b[14..16], pos);
    let sec = numeric(&b[17..19], pos);
    let micros = if end == 19 { 0 } else {
        if !(21..=26).contains(&end) || b[19] != b'.' { subset_error(pos); }
        numeric(&b[20..end], pos) * 10_u32.pow((26-end) as u32)
    };
    // Match datetime constructor validation order for admitted numeric fields.
    if y == 0 { fail(pos, "ParseError: year 0 is out of range"); }
    if !(1..=12).contains(&m) { fail(pos, "ParseError: month must be in 1..12"); }
    if d == 0 || d > month_length(y,m) { fail(pos, "ParseError: day is out of range for month"); }
    if h > 23 { fail(pos, "ParseError: hour must be in 0..23"); }
    if min > 59 { fail(pos, "ParseError: minute must be in 0..59"); }
    if sec > 59 { fail(pos, "ParseError: second must be in 0..59"); }
    let stamp = format!("{y:04}-{m:02}-{d:02}T{h:02}:{min:02}:{sec:02}");
    if micros == 0 { format!("{stamp}+00:00") }
    else { format!("{stamp}.{micros:06}+00:00") }
}
