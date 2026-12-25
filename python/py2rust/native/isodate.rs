// Independently implemented bounded ISO complete-date parser.
// No Python runtime, clock, timezone data, or other dependencies.
use super::py_rt::{fail, Pos};

const MONTH_LEN: [u32;12] = [31,28,31,30,31,30,31,31,30,31,30,31];

fn unsupported(pos: Pos) -> ! {
    fail(pos, "isodate: expected ASCII YYYY-MM-DD in supported subset")
}
fn numeric(slice: &[u8], pos: Pos) -> u32 {
    if slice.iter().any(|b| !b.is_ascii_digit()) { unsupported(pos); }
    slice.iter().fold(0, |acc, b| acc * 10 + u32::from(*b - b'0'))
}
pub fn isoformat(text: String, pos: Pos) -> String {
    let b=text.as_bytes();
    if b.len()!=10 || !text.is_ascii() || b[4]!=b'-' || b[7]!=b'-' {
        unsupported(pos);
    }
    let y=numeric(&b[..4],pos);
    let parsed_month=numeric(&b[5..7],pos);
    let d=numeric(&b[8..],pos);
    // isodate 0.7.2 uses the default month (January) for numeric month 00.
    let m=if parsed_month==0 {1} else {parsed_month};
    if y==0 {fail(pos,"ValueError: year 0 is out of range");}
    if m>12 {fail(pos,"ValueError: month must be in 1..12");}
    let leap=y%4==0 && (y%100!=0 || y%400==0);
    let limit=MONTH_LEN[(m-1) as usize]+u32::from(m==2 && leap);
    if d==0 || d>limit {fail(pos,"ValueError: day is out of range for month");}
    format!("{y:04}-{m:02}-{d:02}")
}
