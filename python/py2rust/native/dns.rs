// Bounded ordinary ASCII DNS presentation names and exact default escaping.
// This module performs local text parsing only; it has no access to networking.
use crate::py_rt::{fail, Pos};

const SCOPE: &str = "dnspython requires an explicitly absolute printable ASCII literal name, 1..1024 bytes";
const ESCAPE: &str = "dns.name.BadEscape: An escaped code in a text format of DNS name is invalid.";
const EMPTY: &str = "dns.name.EmptyLabel: A DNS label is empty.";
const LABEL: &str = "dns.name.LabelTooLong: A DNS label is > 63 octets long.";
const NAME: &str = "dns.name.NameTooLong: A DNS name is > 255 octets long.";

fn parse(input: &str) -> Result<Vec<Vec<u8>>, &'static str> {
    let b=input.as_bytes();
    if !(1..=1024).contains(&b.len()) || !b.iter().all(|c| (32..=126).contains(c)) || b.last()!=Some(&b'.') {
        return Err(SCOPE);
    }
    let slashes=b[..b.len()-1].iter().rev().take_while(|c| **c==b'\\').count();
    if slashes%2 != 0 {return Err(SCOPE);}
    if b==b"." {return Ok(Vec::new());}
    let mut labels: Vec<Vec<u8>>=Vec::new(); let mut label=Vec::new(); let mut i=0;
    while i<b.len() {
        let c=b[i]; i+=1;
        match c {
            b'.'=>{if label.is_empty(){return Err(EMPTY);} labels.push(std::mem::take(&mut label));}
            b'\\'=>{
                let c=*b.get(i).ok_or(ESCAPE)?; i+=1;
                if c.is_ascii_digit(){
                    let d=*b.get(i).ok_or(ESCAPE)?;let e=*b.get(i+1).ok_or(ESCAPE)?;
                    if !d.is_ascii_digit() || !e.is_ascii_digit(){return Err(ESCAPE);}
                    i+=2;
                    let n=(c-b'0') as u16*100+(d-b'0') as u16*10+(e-b'0') as u16;
                    if n>255 {return Err(ESCAPE);} label.push(n as u8);
                }else{label.push(c);}
            }
            _=>label.push(c),
        }
    }
    if !label.is_empty(){return Err(SCOPE);}
    // Validate syntax in full before checking decoded wire length, matching the API's error order.
    if labels.iter().any(|l| l.len()>63){return Err(LABEL);}
    if labels.iter().map(|l|l.len()+1).sum::<usize>()+1>255{return Err(NAME);}
    Ok(labels)
}

pub fn normalize(input: &str, pos: Pos) -> String {
    let labels=parse(input).unwrap_or_else(|e|fail(pos,e));
    if labels.is_empty(){return ".".to_owned();}
    let mut out=String::new();
    for label in labels {
        for c in label {
            if b"\"().;\\@$".contains(&c) {out.push('\\');out.push(c as char);}
            else if (33..=126).contains(&c) {out.push(c as char);}
            else {out.push('\\');out.push((b'0'+c/100) as char);out.push((b'0'+(c/10)%10) as char);out.push((b'0'+c%10) as char);}
        }
        out.push('.');
    }
    out
}
