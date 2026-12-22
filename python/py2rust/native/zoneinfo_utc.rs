// The sole fixed-offset zone UTC. No system time, tzdata, or Python runtime.
use super::py_rt::{fail, Pos};

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Offset;

impl Offset {
    pub fn days(self) -> i128 { 0 }
    pub fn seconds(self) -> i128 { 0 }
    pub fn microseconds(self) -> i128 { 0 }
    pub fn truth(self) -> bool { false }
    pub fn total_seconds(self) -> f64 { 0.0 }
}

impl std::fmt::Display for Offset {
    fn fmt(&self, out: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        out.write_str("0:00:00")
    }
}

// A datetime is supplied only through a restricted literal constructor. Validate
// every field before returning the fixed offset, even where an optimizer knows
// the consumer is constant. None has the same offset for UTC specifically.
#[inline(never)]
pub fn utcoffset(parts: Option<[i32; 8]>, pos: Pos) -> Offset {
    if let Some([year, month, day, hour, minute, second, microsecond, fold]) = parts {
        if !(1..=9999).contains(&year) {
            fail(pos, &format!("ValueError: year {year} is out of range"));
        }
        if !(1..=12).contains(&month) {
            fail(pos, "ValueError: month must be in 1..12");
        }
        let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
        let limit = match month {
            2 => 28 + i32::from(leap),
            4 | 6 | 9 | 11 => 30,
            _ => 31,
        };
        if !(1..=limit).contains(&day) { fail(pos, "ValueError: day is out of range for month"); }
        if !(0..=23).contains(&hour) { fail(pos, "ValueError: hour must be in 0..23"); }
        if !(0..=59).contains(&minute) { fail(pos, "ValueError: minute must be in 0..59"); }
        if !(0..=59).contains(&second) { fail(pos, "ValueError: second must be in 0..59"); }
        if !(0..=999999).contains(&microsecond) { fail(pos, "ValueError: microsecond must be in 0..999999"); }
        if !(0..=1).contains(&fold) { fail(pos, "ValueError: fold must be either 0 or 1"); }
    }
    Offset
}
