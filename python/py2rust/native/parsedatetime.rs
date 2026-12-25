// Independent bounded Gregorian absolute-date projection for parsedatetime 2.6.
// Reference: parsedatetime-2.6-py3-none-any.whl,
// SHA-256 cb96edd7016872f58479e35879294258c71437195760746faffedb692aef000b.
// No package code, clock, timezone or Python runtime is used.
use super::py_rt::{fail, Pos};

fn leap(year: i32) -> bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}
fn month_len(year: i32, month: i32) -> i32 {
    [31,28,31,30,31,30,31,31,30,31,30,31][(month - 1) as usize]
        + i32::from(month == 2 && leap(year))
}
fn valid_day(year: i32, month: i32, day: i32) -> bool {
    (1..=12).contains(&month) && (1..=month_len(year,month)).contains(&day)
}
fn source_fields(fields: [i32; 6], pos: Pos) -> [i32; 6] {
    let [y,m,d,h,mi,s] = fields;
    if !(1..=9999).contains(&y) { fail(pos, &format!("ValueError: year {y} is out of range")); }
    if !(1..=12).contains(&m) { fail(pos, "ValueError: month must be in 1..12"); }
    if !valid_day(y,m,d) { fail(pos, "ValueError: day is out of range for month"); }
    if !(0..=23).contains(&h) { fail(pos, "ValueError: hour must be in 0..23"); }
    if !(0..=59).contains(&mi) { fail(pos, "ValueError: minute must be in 0..59"); }
    if !(0..=59).contains(&s) { fail(pos, "ValueError: second must be in 0..59"); }
    fields
}

pub fn parse_field(text: String, source: [i32; 6], field: usize, source_pos: Pos, parse_pos: Pos) -> i128 {
    let [sy,sm,sd,h,mi,s] = source_fields(source,source_pos);
    let b = text.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-'
        || ![0,1,2,3,5,6,8,9].iter().all(|&i| b[i].is_ascii_digit()) {
        fail(parse_pos,"parsedatetime subset requires strict ASCII YYYY-MM-DD");
    }
    let digits = |a: usize, z: usize| b[a..z].iter().fold(0_i32,|n,&c| n*10+i32::from(c-b'0'));
    let (year,month,day) = (digits(0,4),digits(5,7),digits(8,10));
    if !(1000..=9999).contains(&year) || !valid_day(year,month,day) {
        fail(parse_pos,"parsedatetime subset requires a valid Gregorian target date, year 1000..9999");
    }
    // This particular upstream parser keeps the source time and source
    // weekday/day-of-year even when it replaces the year/month/day.
    let yday = sd + (1..sm).map(|m| month_len(sy,m)).sum::<i32>();
    let prior = sy - 1;
    let ordinal = 365*prior + prior/4 - prior/100 + prior/400 + yday;
    let wday = (ordinal - 1) % 7;
    // The tenth projection is parse()[1] (successful date-only context).
    i128::from([year,month,day,h,mi,s,wday,yday,-1,1][field])
}
