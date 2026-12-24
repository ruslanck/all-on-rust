// Bounded dateutil.relativedelta(months=1): positive calendar-month addition
// for a literal ASCII ISO date. Pure lexical parsing and Gregorian arithmetic.
use super::py_rt::{fail, Pos};

fn month_days(year: u32, month: u32) -> u32 {
    const DAYS: [u32; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    DAYS[(month - 1) as usize] + u32::from(month == 2 && leap)
}

pub fn add_one_month(value: &str, date_pos: Pos, addition_pos: Pos) -> String {
    let b = value.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-'
        || b.iter().enumerate().any(|(i, v)| i != 4 && i != 7 && !v.is_ascii_digit()) {
        fail(date_pos, "ValueError: expected a date in ASCII YYYY-MM-DD form");
    }
    let digits = |part: &[u8]| part.iter().fold(0, |n, b| n * 10 + u32::from(*b - b'0'));
    let year = digits(&b[..4]);
    let month = digits(&b[5..7]);
    let day = digits(&b[8..]);
    if year == 0 { fail(date_pos, "ValueError: year 0 is out of range"); }
    if !(1..=12).contains(&month) { fail(date_pos, "ValueError: month must be in 1..12"); }
    if !(1..=month_days(year, month)).contains(&day) { fail(date_pos, "ValueError: day is out of range for month"); }
    let (year, month) = if month == 12 { (year + 1, 1) } else { (year, month + 1) };
    if year > 9999 { fail(addition_pos, "ValueError: year 10000 is out of range"); }
    let day = day.min(month_days(year, month));
    format!("{year:04}-{month:02}-{day:02}")
}
