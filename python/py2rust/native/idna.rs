// IDNA2008 subset: ASCII LDH and explicitly bounded PVALID lowercase letters.
// RFC 3492 Bootstring/Punycode, no DNS, mapping, normalization or external dependencies.
use super::py_rt::{fail, Pos};
use super::py_bytes::Bytes;
const BASE:u64=36;
fn adapt(mut delta:u64,numpoints:u64,first:bool)->u64 {
    delta=if first {delta/700} else {delta/2};
    delta+=delta/numpoints;
    let mut k=0;
    while delta>455 {delta/=35;k+=36;}
    k+(36*delta)/(delta+38)
}
fn threshold(k:u64,bias:u64)->u64 {if k<=bias+1 {1} else if k>=bias+26 {26} else {k-bias}}
fn digit(d:u64)->Option<char> { match d {0..=25=>Some((b'a'+d as u8) as char),26..=35=>Some((b'0'+(d-26) as u8) as char),_=>None} }
fn value(c:u8)->Option<u64> { match c {b'a'..=b'z'=>Some((c-b'a') as u64),b'0'..=b'9'=>Some((c-b'0'+26) as u64),_=>None} }
fn puny_encode(label:&str)->Option<String> {
    let a:Vec<u64>=label.chars().map(|c|c as u64).collect();
    let mut out:String=label.chars().filter(|c|c.is_ascii()).collect();
    let b=out.len() as u64;
    let mut h=b;
    if b!=0 {out.push('-');}
    let mut n=128u64; let mut delta=0u64; let mut bias=72u64;
    while h<a.len() as u64 {
        let m=*a.iter().filter(|&&c|c>=n).min()?;
        delta=delta.checked_add((m-n).checked_mul(h+1)?)?; n=m;
        for &c in &a {
            if c<n {delta=delta.checked_add(1)?;}
            if c==n {
                let mut q=delta; let mut k=BASE;
                loop {
                    let t=threshold(k,bias); if q<t {break;}
                    out.push(digit(t+(q-t)%(BASE-t))?);
                    q=(q-t)/(BASE-t); k+=BASE;
                }
                out.push(digit(q)?);
                bias=adapt(delta,h+1,h==b); delta=0;h+=1;
            }
        }
        delta=delta.checked_add(1)?;n+=1;
    }
    Some(out)
}
fn puny_decode(s:&str)->Option<String> {
    if !s.is_ascii() || s.is_empty() || s.len()>59 {return None;}
    let mut out=Vec::<u64>::new();let mut j=0usize;
    if let Some(i)=s.rfind('-') {
        if i==0 {return None;}
        out.extend(s.as_bytes()[..i].iter().map(|&c|c as u64));j=i+1;
    }
    let mut n=128u64;let mut i=0u64;let mut bias=72u64;
    let bytes=s.as_bytes();
    while j<bytes.len() {
        let old=i;let mut w=1u64;let mut k=BASE;
        loop {
            let d=value(*bytes.get(j)?)?;j+=1;
            i=i.checked_add(d.checked_mul(w)?)?;
            let t=threshold(k,bias);if d<t {break;}
            w=w.checked_mul(BASE-t)?;k=k.checked_add(BASE)?;
        }
        let m=out.len() as u64+1;
        // A valid Unicode scalar bounds the maximum generalized integer.
        if i/m>0x10ffff || i-old>0x10ffff*m {return None;}
        bias=adapt(i-old,m,old==0);
        n=n.checked_add(i/m)?;i%=m;
        char::from_u32(u32::try_from(n).ok()?)?;
        out.insert(i as usize,n);i+=1;
        if out.len()>63 {return None;}
    }
    out.into_iter().map(|c|char::from_u32(c as u32)).collect()
}
fn valid_label(label:&str,unicode:bool)->bool {
    let c:Vec<char>=label.chars().collect();
    if c.is_empty() || c.len()>63 || c[0]=='-' || c[c.len()-1]=='-' || (c.len()>=4 && c[2]=='-'&&c[3]=='-') {return false;}
    c.iter().all(|&x| {
        if x.is_ascii() {
            x.is_ascii_digit()||x=='-'||if unicode {x.is_ascii_lowercase()} else {x.is_ascii_alphabetic()}
        } else {
            unicode && matches!(x,'\u{00df}'..='\u{00f6}'|'\u{00f8}'..='\u{00ff}'|'\u{0430}'..='\u{044f}'|'\u{0451}')
        }
    })
}
fn alabel(label:&str)->Option<(String,String)> {
    if label.is_ascii() {
        if label.len()>63 || label.is_empty() {return None;}
        let lower=label.to_ascii_lowercase();
        if let Some(payload)=lower.strip_prefix("xn--") {
            let u=puny_decode(payload)?;
            if u.is_ascii() || !valid_label(&u,true) || puny_encode(&u)?.as_str()!=payload {return None;}
            return Some((label.to_owned(),u));
        }
        if !valid_label(label,false) {return None;}
        Some((label.to_owned(),lower))
    } else {
        if !valid_label(label,true) {return None;}
        let encoded=format!("xn--{}",puny_encode(label)?);
        if encoded.len()>63 {return None;}
        Some((encoded,label.to_owned()))
    }
}
fn domain(s:&str)->Option<(String,String)> {
    if s.is_empty()||s.len()>4096 {return None;}
    let trailing=s.ends_with('.');
    let core=if trailing {&s[..s.len()-1]} else {s};
    let mut a=String::new();let mut u=String::new();
    for label in core.split('.') {
        let (x,y)=alabel(label)?;
        if !a.is_empty() {a.push('.');u.push('.');}
        a.push_str(&x);u.push_str(&y);
        if a.len()>253 {return None;}
    }
    if trailing {a.push('.');u.push('.');}
    Some((a,u))
}
pub fn encode(s:String,pos:Pos)->Bytes {
    let (a,_)=domain(&s).unwrap_or_else(||fail(pos,"IDNAError: outside supported IDNA2008 domain subset"));
    Bytes::from_vec(a.into_bytes())
}
pub fn decode(s:String,pos:Pos)->String {
    let (_,u)=domain(&s).unwrap_or_else(||fail(pos,"IDNAError: outside supported IDNA2008 domain subset"));
    u
}
pub fn decode_bytes(s:Bytes,pos:Pos)->String {
    if !s.as_slice().is_ascii() {fail(pos,"IDNAError: decode bytes must be ASCII");}
    decode(String::from_utf8(s.as_slice().to_vec()).unwrap(),pos)
}
