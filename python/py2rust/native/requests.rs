// Pure bounded URL preparation, no transport, credentials, DNS, or external runtime.
use crate::py_rt::{fail, Pos};
pub enum Param<'a> { Text(&'a str), Int(i64), Bool(bool), Omitted }
const HEX:&[u8;16]=b"0123456789ABCDEF";
fn unreserved(b:u8)->bool{b.is_ascii_alphanumeric()||b"-._~".contains(&b)}
fn allowed(b:u8,extra:bool)->bool{unreserved(b)||b"!$&'()*+,;=:@/".contains(&b)||(extra&&b==b'?')}
fn nibble(b:u8)->Option<u8>{match b {b'0'..=b'9'=>Some(b-b'0'),b'A'..=b'F'=>Some(b-b'A'+10),b'a'..=b'f'=>Some(b-b'a'+10),_=>None}}
fn escape(out:&mut String,b:u8){out.push('%');out.push(HEX[(b>>4)as usize]as char);out.push(HEX[(b&15)as usize]as char)}
fn canonical(s:&str,extra:bool)->Option<String>{
    let mut out=String::new();let bytes=s.as_bytes();let mut i=0;
    while i<bytes.len(){let b=bytes[i];if b==b'%' {
        let v=nibble(*bytes.get(i+1)?)?*16+nibble(*bytes.get(i+2)?)?;
        if unreserved(v){out.push(v as char)}else{escape(&mut out,v)} i+=3;
    }else if allowed(b,extra){out.push(b as char);i+=1;}else{return None}}
    Some(out)
}
fn base_parts(url:&str)->Option<(String,String,String)>{
    if url.len()>2048 || !url.is_ascii() || !url.get(..8)?.eq_ignore_ascii_case("https://"){return None}
    let rest=&url[8..];let (rest,fragment)=rest.split_once('#').unwrap_or((rest,""));
    let (rest,query)=rest.split_once('?').unwrap_or((rest,""));
    let (authority,path)=rest.split_once('/').unwrap_or((rest,""));
    let (host,port)=match authority.split_once(':'){Some((h,p))=>{
        if p.is_empty()||p.len()>8||!p.bytes().all(|b|b.is_ascii_digit()){return None}
        let n=p.parse::<u16>().ok()?;if n==0{return None}(h,Some(n))
    },None=>(authority,None)};
    if host.len()>253{return None}
    let labels:Vec<_>=host.split('.').collect();if labels.len()<2||!labels.last()?.as_bytes().first()?.is_ascii_alphabetic(){return None}
    for l in labels {let bs=l.as_bytes();if bs.len()>63||!bs.first()?.is_ascii_alphanumeric()||!bs.last()?.is_ascii_alphanumeric()||!bs.iter().all(|b| b.is_ascii_alphanumeric()||*b==b'-')|| l.get(..4).is_some_and(|s|s.eq_ignore_ascii_case("xn--")) {return None}}
    if path.split('/').any(|p| p=="."||p==".."){return None}
    let mut base=String::from("https://");base.push_str(&host.to_ascii_lowercase());
    if let Some(p)=port{base.push(':');base.push_str(&p.to_string());}
    base.push('/');base.push_str(&canonical(path,false)?);
    Some((base,canonical(query,true)?,canonical(fragment,true)?))
}
fn form(out:&mut String,s:&str){for b in s.bytes(){if unreserved(b){out.push(b as char)}else if b==b' '{out.push('+')}else{escape(out,b)}}}
pub fn prepare_url(url:&str,params:&[(&str,&[Param<'_>])],pos:Pos)->String{
    let (mut out,mut query,fragment)=base_parts(url).unwrap_or_else(||fail(pos,"requests requires a bounded ordinary HTTPS URL"));
    if params.len()>64{fail(pos,"requests parameter entries exceed 64")}
    let mut count=0usize;let mut total=0usize;
    for &(key,values) in params {
        if key.len()>256||values.len()>16{fail(pos,"requests key or sequence exceeds bound")}
        for value in values {
            let buffer;let text=match value {
                Param::Text(s)=>*s,Param::Int(v)=>{buffer=v.to_string();&buffer},
                Param::Bool(v)=>if *v{"True"}else{"False"},Param::Omitted=>continue};
            if text.len()>256{fail(pos,"requests parameter value exceeds bound")}
            count+=1;total+=key.len()+text.len();
            if count>256||total>131072{fail(pos,"requests expanded parameters exceed bound")}
            if !query.is_empty(){query.push('&')}form(&mut query,key);query.push('=');form(&mut query,text);
        }
    }
    if !query.is_empty(){out.push('?');out.push_str(&query)}
    if !fragment.is_empty(){out.push('#');out.push_str(&fragment)}
    if out.len()>400000{fail(pos,"requests prepared URL exceeds bound")}out
}
