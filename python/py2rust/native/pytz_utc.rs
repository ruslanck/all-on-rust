// Independent Gregorian UTC-localization projection; no timezone database/runtime.
use super::py_rt::{fail, Pos};

pub fn localize_iso(fields: [i32; 7], pos: Pos) -> String {
    let [y,m,d,h,mi,s,us] = fields;
    if !(1..=9999).contains(&y) {fail(pos,&format!("ValueError: year {y} is out of range"));}
    if !(1..=12).contains(&m) {fail(pos,"ValueError: month must be in 1..12");}
    let months=[31,28,31,30,31,30,31,31,30,31,30,31];
    let leap=y%4==0 && (y%100!=0 || y%400==0);
    let max=months[(m-1) as usize]+i32::from(m==2 && leap);
    if !(1..=max).contains(&d) {fail(pos,"ValueError: day is out of range for month");}
    if !(0..=23).contains(&h) {fail(pos,"ValueError: hour must be in 0..23");}
    if !(0..=59).contains(&mi) {fail(pos,"ValueError: minute must be in 0..59");}
    if !(0..=59).contains(&s) {fail(pos,"ValueError: second must be in 0..59");}
    if !(0..=999999).contains(&us) {fail(pos,"ValueError: microsecond must be in 0..999999");}
    let mut result=format!("{y:04}-{m:02}-{d:02}T{h:02}:{mi:02}:{s:02}");
    if us!=0 {result.push_str(&format!(".{us:06}"));}
    result.push_str("+00:00");
    result
}
