// Independent bounded UTC timestamp formatter. No ambient clock, zone database,
// Python runtime or external data used by the emitted Rust.
use super::py_rt::{fail, Pos};

const MONTH_LEN: [u32;12] = [31,28,31,30,31,30,31,31,30,31,30,31];

fn canonical_error(pos: Pos) -> ! {
    fail(pos, "arrow: expected ASCII YYYY-MM-DDTHH:MM:SS[.fraction 1..6 digits](Z|+00:00) in supported subset")
}
fn numeric(slice: &[u8], pos: Pos) -> u32 {
    if slice.is_empty() || slice.iter().any(|b| !b.is_ascii_digit()) {
        canonical_error(pos);
    }
    slice.iter().fold(0, |acc, b| acc * 10 + u32::from(*b - b'0'))
}
fn days(y: u32,m: u32) -> u32 {
    MONTH_LEN[(m-1) as usize] + u32::from(m==2 && y%4==0 && (y%100!=0 || y%400==0))
}
pub fn isoformat(text: String,pos: Pos) -> String {
    if !(20..=32).contains(&text.len()) || !text.is_ascii() { canonical_error(pos); }
    let b=text.as_bytes();
    let end=if b.ends_with(b"Z") {b.len()-1}
        else if b.ends_with(b"+00:00") {b.len()-6}
        else {canonical_error(pos)};
    if end<19 || b[4]!=b'-' || b[7]!=b'-' || b[10]!=b'T' || b[13]!=b':' || b[16]!=b':' {
        canonical_error(pos);
    }
    let mut y=numeric(&b[..4],pos);
    let mut m=numeric(&b[5..7],pos);
    let mut d=numeric(&b[8..10],pos);
    let mut h=numeric(&b[11..13],pos);
    let min=numeric(&b[14..16],pos);
    let sec=numeric(&b[17..19],pos);
    let micros=if end==19 {0} else {
        if !(21..=26).contains(&end) || b[19]!=b'.' { canonical_error(pos); }
        numeric(&b[20..end],pos)*10_u32.pow((26-end) as u32)
    };
    let rollover=h==24;
    if rollover {
        if min!=0 {fail(pos,"ParserError: Midnight at the end of day must not contain minutes");}
        if sec!=0 {fail(pos,"ParserError: Midnight at the end of day must not contain seconds");}
        if micros!=0 {fail(pos,"ParserError: Midnight at the end of day must not contain microseconds");}
        h=0;
    }
    if y==0 {fail(pos,"ValueError: year 0 is out of range");}
    if !(1..=12).contains(&m) {fail(pos,"ValueError: month must be in 1..12");}
    if d==0 || d>days(y,m) {fail(pos,"ValueError: day is out of range for month");}
    if h>23 {fail(pos,"ValueError: hour must be in 0..23");}
    if min>59 {fail(pos,"ValueError: minute must be in 0..59");}
    if sec>59 {fail(pos,"ValueError: second must be in 0..59");}
    if rollover {
        d+=1;
        if d>days(y,m) {
            d=1;
            m+=1;
            if m==13 {
                m=1;
                y+=1;
                if y==10000 {fail(pos,"OverflowError: date value out of range");}
            }
        }
    }
    let base=format!("{y:04}-{m:02}-{d:02}T{h:02}:{min:02}:{sec:02}");
    if micros==0 { format!("{base}+00:00") }
    else { format!("{base}.{micros:06}+00:00") }
}
