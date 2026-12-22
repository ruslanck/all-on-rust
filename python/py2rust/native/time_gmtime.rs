// Fixed POSIX seconds -> UTC on the proleptic Gregorian calendar.
// No host clock, locale, leap-second tables, libc or zone database.
use super::py_rt::{fail, Pos};

const MIN_TIMESTAMP: i64 = -62_135_596_800;
const MAX_TIMESTAMP: i64 = 253_402_300_799;
const SECONDS_PER_DAY: i64 = 86_400;
const DAYS_TO_EPOCH: i64 = 719_162;
const FIELD_NAMES: [&str; 9] = [
    "tm_year", "tm_mon", "tm_mday", "tm_hour", "tm_min", "tm_sec", "tm_wday", "tm_yday", "tm_isdst",
];

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct StructTime([i64; 9]);

impl StructTime {
    pub fn len(&self) -> i128 { 9 }

    pub fn field(&self, index: usize) -> i128 {
        i128::from(self.0[index])
    }

    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let index = if index < 0 { index + self.len() } else { index };
        if !(0..self.len()).contains(&index) {
            fail(pos, "IndexError: tuple index out of range");
        }
        self.field(index as usize)
    }

    pub fn zone(&self) -> String { "GMT".to_owned() }

    pub fn gmtoff(&self) -> i128 { 0 }
}

impl std::fmt::Display for StructTime {
    fn fmt(&self, dst: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        dst.write_str("time.struct_time(")?;
        for (index, (name, value)) in FIELD_NAMES.iter().zip(self.0).enumerate() {
            if index != 0 { dst.write_str(", ")?; }
            write!(dst, "{name}={value}")?;
        }
        dst.write_str(")")
    }
}

#[inline(never)]
pub fn gmtime(timestamp: i64) -> StructTime {
    assert!((MIN_TIMESTAMP..=MAX_TIMESTAMP).contains(&timestamp));
    // Euclidean remainder keeps the time-of-day positive before the epoch.
    let day = timestamp.div_euclid(SECONDS_PER_DAY);
    let secs = timestamp.rem_euclid(SECONDS_PER_DAY);

    // Split days since 0001-01-01 into complete Gregorian periods.
    // Capping the century and one-year components keeps the last leap day
    // of a complete period in the last year rather than the next period.
    let ordinal = day + DAYS_TO_EPOCH;
    let q400 = ordinal / 146_097;
    let within400 = ordinal % 146_097;
    let q100 = (within400 / 36_524).min(3);
    let within100 = within400 - q100 * 36_524;
    let q4 = within100 / 1461;
    let within4 = within100 % 1461;
    let q1 = (within4 / 365).min(3);
    let year = 1 + q400 * 400 + q100 * 100 + q4 * 4 + q1;
    let yday = within4 - q1 * 365;
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);

    let lengths = [31, if leap { 29 } else { 28 }, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    let mut mday = yday;
    let mut month = 1;
    for length in lengths {
        if mday < length { break; }
        mday -= length;
        month += 1;
    }

    StructTime([year, month, mday + 1, secs / 3600, secs / 60 % 60, secs % 60,
                ordinal % 7, yday + 1, 0])
}
