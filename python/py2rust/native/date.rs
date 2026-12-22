// Constrained datetime.date parser/formatter; proleptic Gregorian calendar.
// No clock, timezone state, filesystem, or Python runtime is needed.
use super::py_rt::{fail, Pos};

const MONTH_DAYS: [u32; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

fn date_parts(value: &str) -> Result<(u32, u32, u32), &'static str> {
    let source = value.as_bytes();
    if source.len() != 10
        || source[4] != b'-'
        || source[7] != b'-'
        || source.iter().enumerate().any(|(i, b)| i != 4 && i != 7 && !b.is_ascii_digit())
    {
        // This form is already rejected at translation by the frontend.
        return Err("ValueError: expected a date in ASCII YYYY-MM-DD form");
    }
    let digits = |part: &[u8]| part.iter().fold(0, |n, b| n * 10 + u32::from(*b - b'0'));
    let year = digits(&source[..4]);
    let month = digits(&source[5..7]);
    let day = digits(&source[8..]);
    if year == 0 {
        return Err("ValueError: year 0 is out of range");
    }
    if !(1..=12).contains(&month) {
        return Err("ValueError: month must be in 1..12");
    }
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    let days = MONTH_DAYS[(month - 1) as usize] + u32::from(month == 2 && leap);
    if !(1..=days).contains(&day) {
        return Err("ValueError: day is out of range for month");
    }
    Ok((year, month, day))
}

#[inline(never)]
pub fn parse_iso_date(value: &str, pos: Pos) -> String {
    match date_parts(value) {
        Ok((year, month, day)) => format!("{year:04}-{month:02}-{day:02}"),
        Err(message) => fail(pos, message),
    }
}
