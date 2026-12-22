// An explicit UTC datetime literal for email.utils.format_datetime.
// No system clock, timezone database, locale, or Python runtime is consulted.
use super::py_rt::{fail, Pos};

const WEEKDAYS: [&str; 7] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTHS: [&str; 12] = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];
const MONTH_LENGTHS: [i32; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const MONTH_STARTS: [i32; 12] = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];

#[inline(never)]
pub fn format_datetime(parts: [i32; 7], gmt: bool, pos: Pos) -> String {
    let [year, month, day, hour, minute, second, microsecond] = parts;
    if !(1..=9999).contains(&year) {
        fail(pos, &format!("ValueError: year {year} is out of range"));
    }
    if !(1..=12).contains(&month) {
        fail(pos, "ValueError: month must be in 1..12");
    }
    let index = (month - 1) as usize;
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    let days = MONTH_LENGTHS[index] + i32::from(leap && month == 2);
    if !(1..=days).contains(&day) {
        fail(pos, "ValueError: day is out of range for month");
    }
    if !(0..=23).contains(&hour) {
        fail(pos, "ValueError: hour must be in 0..23");
    }
    if !(0..=59).contains(&minute) {
        fail(pos, "ValueError: minute must be in 0..59");
    }
    if !(0..=59).contains(&second) {
        fail(pos, "ValueError: second must be in 0..59");
    }
    if !(0..=999_999).contains(&microsecond) {
        fail(pos, "ValueError: microsecond must be in 0..999999");
    }

    // Day 0 of the proleptic Gregorian calendar (0001-01-01) is Monday.
    let prev = year - 1;
    let days_before_year = 365 * prev + prev / 4 - prev / 100 + prev / 400;
    let ordinal = days_before_year + MONTH_STARTS[index] + i32::from(leap && month > 2) + day - 1;
    let weekday = WEEKDAYS[(ordinal % 7) as usize];
    let month_name = MONTHS[index];
    let zone = if gmt { "GMT" } else { "+0000" };
    format!("{weekday}, {day:02} {month_name} {year:04} {hour:02}:{minute:02}:{second:02} {zone}")
}
