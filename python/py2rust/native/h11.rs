// Fresh bounded GET wire serializer. No socket, transport, body or protocol state.
use crate::py_rt::{fail, Pos};
use crate::py_bytes::Bytes;

const LIMIT: usize = 65536;
fn valid_target(target: &[u8]) -> bool {
    if target.is_empty() || target.len() > 2048 || target[0] != b'/' || target.starts_with(b"//") { return false; }
    let mut i=0;
    while i<target.len() {
        let c=target[i];
        if c==b'%' {
            if i+2>=target.len() || !target[i+1].is_ascii_hexdigit() || !target[i+2].is_ascii_hexdigit() {return false;}
            i+=3;
        } else {
            if !c.is_ascii_alphanumeric() && !b"-._~!$&'()*+,;=:@/?".contains(&c) {return false;}
            i+=1;
        }
    }
    true
}
fn valid_host(value: &[u8]) -> bool {
    let split=value.iter().position(|&b|b==b':');
    let host=&value[..split.unwrap_or(value.len())];
    if host.len()>253 {return false;}
    if let Some(i)=split {
        let port=&value[i+1..];
        if port.is_empty() || port.len()>5 || !port.iter().all(u8::is_ascii_digit) {return false;}
        let n=port.iter().fold(0u32,|n,&b|n*10+u32::from(b-b'0'));
        if !(1..=65535).contains(&n) {return false;}
    }
    let mut labels=host.split(|&b|b==b'.');
    let mut count=0;
    let mut final_letter=false;
    for label in &mut labels {
        if label.is_empty() || label.len()>63 || !label[0].is_ascii_alphanumeric()
            || !label[label.len()-1].is_ascii_alphanumeric()
            || label.get(..4).is_some_and(|p|p.eq_ignore_ascii_case(b"xn--"))
            || !label.iter().all(|b|b.is_ascii_alphanumeric()||*b==b'-') {return false;}
        count+=1; final_letter=label[0].is_ascii_alphabetic();
    }
    count>=2 && final_letter
}
fn valid_name(name: &[u8])->bool {
    if name.is_empty() || name.len()>64 {return false;}
    for fixed in [b"host".as_slice(),b"accept",b"accept-language",b"accept-encoding",b"user-agent"] {
        if name.eq_ignore_ascii_case(fixed) {return true;}
    }
    match name.get(..7) {
        Some(p) if p.eq_ignore_ascii_case(b"x-demo-") => name.len()>=8 && name[7].is_ascii_alphanumeric()
            && name[8..].iter().all(|b|b.is_ascii_alphanumeric()||*b==b'-'),
        _ => false
    }
}
fn valid_value(value:&[u8])->bool {
    if value.len()>4096 {return false;}
    if value.is_empty(){return true;}
    let visible=|b:u8|(0x21..=0x7e).contains(&b);
    visible(value[0])&&visible(value[value.len()-1])
        &&value.iter().all(|&b|visible(b)||b==b' '||b==b'\t')
}
pub fn encode(method: &[u8], target: &[u8], version: &[u8], headers: &[(&[u8], &[u8])]) -> Option<Vec<u8>> {
    if method!=b"GET" || version!=b"1.1" || !valid_target(target) || !(1..=64).contains(&headers.len()) {return None;}
    let mut size=4usize.checked_add(target.len())?.checked_add(b" HTTP/1.1\r\n\r\n".len())?;
    let mut host=None;
    for (i,(name,value)) in headers.iter().enumerate() {
        if !valid_name(name)||!valid_value(value){return None;}
        if name.eq_ignore_ascii_case(b"host"){
            if host.is_some()||!valid_host(value){return None;}
            host=Some(i);
        }
        size=size.checked_add(name.len())?.checked_add(value.len())?.checked_add(4)?;
        if size>LIMIT{return None;}
    }
    let host=host?;
    let mut wire=Vec::with_capacity(size);
    wire.extend_from_slice(b"GET ");
    wire.extend_from_slice(target);
    wire.extend_from_slice(b" HTTP/1.1\r\n");
    let mut line=|(name,value):(&[u8],&[u8])|{
        wire.extend_from_slice(name);wire.extend_from_slice(b": ");wire.extend_from_slice(value);wire.extend_from_slice(b"\r\n");
    };
    line(headers[host]);
    for (i,&pair) in headers.iter().enumerate(){if i!=host{line(pair);}}
    wire.extend_from_slice(b"\r\n");
    debug_assert_eq!(wire.len(),size);
    Some(wire)
}
pub fn send_get(method:&[u8],target:&[u8],version:&[u8],headers:&[(&[u8],&[u8])],pos:Pos)->Bytes{
    Bytes::from_vec(encode(method,target,version,headers).unwrap_or_else(||fail(pos,"h11 GET request outside bounded wire subset")))
}
