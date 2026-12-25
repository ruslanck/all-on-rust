// Independent Gregorian day arithmetic, without Python runtime, clock or zones.
use super::py_rt::{fail, Pos};

const MONTH_LEN: [i64; 12] = [31,28,31,30,31,30,31,31,30,31,30,31];
const MAX_ORDINAL: i64 = 3652059;

pub struct Date { ordinal: i64 }

fn month_len(y: i64, m: i64) -> i64 {
    MONTH_LEN[(m-1) as usize] + i64::from(m==2 && y%4==0 && (y%100!=0 || y%400==0))
}
fn before_year(y: i64) -> i64 {
    let n=y-1;
    n*365+n/4-n/100+n/400
}
fn constructor_int(x:i128, pos:Pos)->i64 {
    // Match CPython 3.12 on Linux x86_64 (LP64 C long and 32-bit C int).
    if x < i64::MIN as i128 || x > i64::MAX as i128 {
        fail(pos,"OverflowError: Python int too large to convert to C long");
    }
    if x < i32::MIN as i128 {fail(pos,"OverflowError: signed integer is less than minimum");}
    if x > i32::MAX as i128 {fail(pos,"OverflowError: signed integer is greater than maximum");}
    x as i64
}
pub fn date(year:i128, month:i128, day:i128, pos:Pos)->Date {
    let y=constructor_int(year,pos);
    let m=constructor_int(month,pos);
    let d=constructor_int(day,pos);
    if !(1..=9999).contains(&y) {fail(pos,&format!("ValueError: year {y} is out of range"));}
    if !(1..=12).contains(&m) {fail(pos,"ValueError: month must be in 1..12");}
    if d<1 || d>month_len(y,m) {fail(pos,"ValueError: day is out of range for month");}
    let ordinal=before_year(y)+(1..m).map(|i|month_len(y,i)).sum::<i64>()+d;
    Date{ordinal}
}
pub fn add_days_iso(value:Date,n:i128,pos:Pos)->String {
    if n<i32::MIN as i128 || n>i32::MAX as i128 {fail(pos,"OverflowError: Python int too large to convert to C int");}
    if !(-999999999..=999999999).contains(&n) {
        fail(pos,&format!("OverflowError: days={n}; must have magnitude <= 999999999"));
    }
    let ordinal=value.ordinal+n as i64;
    if !(1..=MAX_ORDINAL).contains(&ordinal) {fail(pos,"OverflowError: date value out of range");}
    // Bounded binary search: largest year whose first ordinal is <= result.
    let (mut lo,mut hi)=(1_i64,10000_i64);
    while hi-lo>1 {
        let mid=(lo+hi)/2;
        if before_year(mid)<ordinal {lo=mid;} else {hi=mid;}
    }
    let mut day=ordinal-before_year(lo);
    let mut month=1;
    while day>month_len(lo,month) {
        day-=month_len(lo,month);
        month+=1;
    }
    format!("{lo:04}-{month:02}-{day:02}")
}
