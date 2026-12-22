// CPython 3.12.16 subset: proleptic Gregorian calendar, no clock or I/O.
use super::py_rt::{fail, Pos};

const MONTH_DAYS: [i128; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const WEEKDAY_NAMES: [&str; 7] = [
    "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY",
];

pub fn isleap(year: i128) -> bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}

/// The first field is represented as a number internally, but the
/// translator keeps its Day type distinct from integers in Python code.
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct MonthRange(pub i128, pub i128);

impl MonthRange {
    pub fn len(&self) -> i128 { 2 }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        match index {
            -2 | 0 => self.0,
            -1 | 1 => self.1,
            _ => fail(pos, "IndexError: tuple index out of range"),
        }
    }
}

impl std::fmt::Display for MonthRange {
    fn fmt(&self, dst: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(dst, "(calendar.{}, {})", WEEKDAY_NAMES[self.0 as usize], self.1)
    }
}

fn month_parts(year: i128, month: i128) -> Option<MonthRange> {
    if !(1..=12).contains(&month) { return None; }
    // A Gregorian 400-year cycle comprises exactly 20,871 weeks; move
    // into the representative cycle 2000..=2399 without large products.
    let representative = 2000 + year.rem_euclid(400);
    let completed = representative - 1;
    let leap = isleap(representative);
    let month_index = (month - 1) as usize;
    let prior_years = completed * 365 + completed / 4 - completed / 100 + completed / 400;
    let prior_months = MONTH_DAYS[..month_index].iter().sum::<i128>()
        + i128::from(month > 2 && leap);
    let weekday = (prior_years + prior_months) % 7;
    let ndays = MONTH_DAYS[month_index] + i128::from(month == 2 && leap);
    Some(MonthRange(weekday, ndays))
}

#[inline(never)]
pub fn monthrange(year: i128, month: i128, pos: Pos) -> MonthRange {
    match month_parts(year, month) {
        Some(result) => result,
        None => fail(pos, &format!("calendar.IllegalMonthError: bad month number {month}; must be 1-12")),
    }
}
