// Canonical raw BIFF2 worksheet, one A1 LABEL or INTEGER record.
// Not a general XLS/CFB parser; no formulas, external links, files or macros.
use super::py_rt::{fail,Pos};
const PREFIX:&[u8]=b"\x09\x00\x04\x00\x02\x00\x10\x00\x42\x00\x02\x00\xe4\x04";
const EOF:&[u8]=b"\x0a\x00\x00\x00";
enum Cell<'a>{Text(&'a [u8]),Integer(u16)}
fn parse(wire:&[u8])->Option<Cell<'_>>{
    if !(30..=285).contains(&wire.len()){return None}
    let body=wire.strip_prefix(PREFIX)?.strip_suffix(EOF)?;
    if body.len()<4{return None}
    let kind=u16::from_le_bytes([body[0],body[1]]);
    let n=usize::from(u16::from_le_bytes([body[2],body[3]]));
    let payload=&body[4..];
    if n!=payload.len()||payload.len()<8||payload[..7]!=[0;7]{return None}
    match kind{
        4=>{
            let count=usize::from(payload[7]);
            let data=&payload[8..];
            if data.len()!=count||!data.iter().all(|&b|(0x20..=0x7e).contains(&b)||(0xa0..=0xff).contains(&b)){return None}
            Some(Cell::Text(data))
        }
        2 if n==9=>Some(Cell::Integer(u16::from_le_bytes([payload[7],payload[8]]))),
        _=>None,
    }
}
pub fn text(wire:&[u8],pos:Pos)->String{
    match parse(wire){
        Some(Cell::Text(data))=>data.iter().copied().map(char::from).collect(),
        _=>fail(pos,"ValueError: xlrd wire outside canonical BIFF2 LABEL grammar"),
    }
}
pub fn integer(wire:&[u8],pos:Pos)->f64{
    match parse(wire){
        Some(Cell::Integer(n))=>f64::from(n),
        _=>fail(pos,"ValueError: xlrd wire outside canonical BIFF2 INTEGER grammar"),
    }
}
