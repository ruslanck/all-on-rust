// Bounded offline URL formation; no HTTP, credentials, DNS, external runtime.
use crate::py_rt::{fail, Pos};
pub enum Param<'a> { Text(&'a str), Int(i64), Bool(bool), NoneValue }
const HEX:&[u8;16]=b"0123456789ABCDEF";
fn unreserved(b:u8)->bool{b.is_ascii_alphanumeric()||b"-._~".contains(&b)}
fn allowed(b:u8,extra:bool)->bool{unreserved(b)||b"!$&'()*+,;=:@/".contains(&b)||(extra&&b==b'?')}
fn escape(out:&mut String,b:u8){out.push('%');out.push(HEX[(b>>4)as usize]as char);out.push(HEX[(b&15)as usize]as char)}
fn valid_component(s:&str,extra:bool)->bool{
 let b=s.as_bytes();let mut i=0;
 while i<b.len(){if b[i]==b'%' {if i+2>=b.len()||!b[i+1].is_ascii_hexdigit()||!b[i+2].is_ascii_hexdigit(){return false}i+=3;}else if allowed(b[i],extra){i+=1;}else{return false}}
 true
}
fn base_parts(url:&str)->Option<(String,Option<&str>)>{
 if url.len()>2048 || !url.is_ascii() || !url.get(..8)?.eq_ignore_ascii_case("https://"){return None}
 let rest=&url[8..];let (rest,fragment)=match rest.split_once('#'){Some((a,b))=>(a,Some(b)),None=>(rest,None)};
 let (rest,query)=rest.split_once('?').unwrap_or((rest,""));
 let (authority,path)=match rest.find('/'){Some(i)=>(&rest[..i],&rest[i..]),None=>(rest,"")};
 let (host,port)=match authority.split_once(':'){Some((h,p))=>{
 if p.is_empty()||p.len()>8||!p.bytes().all(|b|b.is_ascii_digit()){return None}
 (h,Some(p.parse::<u16>().ok()?))
 },None=>(authority,None)};
 if host.len()>253{return None}
 let labels:Vec<_>=host.split('.').collect();if labels.len()<2||!labels.last()?.as_bytes().first()?.is_ascii_alphabetic(){return None}
 for l in labels {let bs=l.as_bytes();if bs.len()>63||!bs.first()?.is_ascii_alphanumeric()||!bs.last()?.is_ascii_alphanumeric()||!bs.iter().all(|b| b.is_ascii_alphanumeric()||*b==b'-')|| l.get(..4).is_some_and(|s|s.eq_ignore_ascii_case("xn--")) {return None}}
 if !valid_component(path,false)||!valid_component(query,true)||fragment.is_some_and(|f|!valid_component(f,true)){return None}
 let mut base=String::from("https://");base.push_str(&host.to_ascii_lowercase());
 if let Some(p)=port{if p!=443||!url.starts_with("https://"){base.push(':');base.push_str(&p.to_string());}}
 // HTTPX 0.28.1 keeps percent escapes (including letter case), does not
 // add a slash to an empty path and drops only literal dot segments.
 let mut parts:Vec<&str>=Vec::new();for component in path.split('/') {
  if component=="." {continue}
  if component==".." {if !parts.is_empty()&&parts.as_slice()!=[""]{parts.pop();}}
  else{parts.push(component)}
 }
 base.push_str(&parts.join("/"));
 Some((base,fragment))
}
fn form(out:&mut String,s:&str){for b in s.bytes(){if unreserved(b){out.push(b as char)}else if b==b' '{out.push('+')}else{escape(out,b)}}}
pub fn prepare_url(url:&str,params:&[(&str,&[Param<'_>])],pos:Pos)->String{
 let (mut out,fragment)=base_parts(url).unwrap_or_else(||fail(pos,"httpx requires a bounded ordinary HTTPS URL"));
 if params.len()>64{fail(pos,"httpx parameter entries exceed 64")}
 let mut groups:Vec<(&str,Vec<String>)>=Vec::new();let mut count=0usize;let mut total=0usize;
 for &(key,values) in params {
  if key.len()>256||values.len()>16{fail(pos,"httpx key or sequence exceeds bound")}
  let index=match groups.iter().position(|g|g.0==key){Some(i)=>i,None=>{groups.push((key,Vec::new()));groups.len()-1}};
  for value in values {
   let text=match value{Param::Text(v)=>{if v.len()>256{fail(pos,"httpx string exceeds bound")}v.to_string()},Param::Int(v)=>v.to_string(),Param::Bool(v)=>v.to_string(),Param::NoneValue=>String::new()};
   count+=1;total+=key.len()+text.len();if count>256||total>20000{fail(pos,"httpx expanded parameters exceed bound")}
   groups[index].1.push(text);
  }
 }
 if !params.is_empty(){
  out.push('?');let mut first=true;
  for (key,values) in groups {for text in values {if !first{out.push('&')}first=false;form(&mut out,key);out.push('=');form(&mut out,&text)}}
 }
 if let Some(f)=fragment{out.push('#');out.push_str(f)}
 out
}
