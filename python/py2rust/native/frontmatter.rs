// Independent strict literal front matter grammar. No general YAML parser,
// no execution, tags, aliases, directives, nested objects or I/O.
use super::py_rt::{fail,Pos};
#[derive(Clone,Copy)]
enum Scalar<'a>{Str(&'a str),Int(i128),Bool(bool),Null}
struct Post<'a>{fields:Vec<(&'a str,Scalar<'a>)>,body:&'a str}
fn ordinary(c:char)->bool{matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}')}
fn key_ok(key:&str)->bool{
 let b=key.as_bytes();(1..=32).contains(&b.len())&&b[0].is_ascii_lowercase()&&b[1..].iter().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||*c==b'_')&&!matches!(key,"true"|"false"|"null"|"yes"|"no"|"on"|"off")
}
fn scalar(s:&str)->Option<Scalar<'_>>{
 match s{"true"=>return Some(Scalar::Bool(true)),"false"=>return Some(Scalar::Bool(false)),"null"=>return Some(Scalar::Null),"0"=>return Some(Scalar::Int(0)),_=>{}}
 if let Some(inner)=s.strip_prefix('"').and_then(|v|v.strip_suffix('"')){
  let mut count=0usize;
  for c in inner.chars(){count+=1;if count>256||!ordinary(c)||matches!(c,'"'|'\\'|'\u{2028}'|'\u{2029}') {return None;}}
  return Some(Scalar::Str(inner))
 }
 let digits=s.strip_prefix('-').unwrap_or(s).as_bytes();
 if !(1..=18).contains(&digits.len())||!matches!(digits[0],b'1'..=b'9')||!digits.iter().all(u8::is_ascii_digit){return None}
 Some(Scalar::Int(s.parse().ok()?))
}
fn parse(wire:&str)->Option<Post<'_>>{
 if wire.len()>8192{return None}
 let mut rest=wire.strip_prefix("---\n")?;
 let mut fields=Vec::new();
 loop{
  let (line,tail)=rest.split_once('\n')?;rest=tail;
  if line=="---"{break}
  if fields.len()==32{return None}
  let (key,value)=line.split_once(": ")?;
  if !key_ok(key)||fields.iter().any(|(k,_)|*k==key){return None}
  fields.push((key,scalar(value)?));
 }
 if rest.len()>4096||!rest.chars().all(|c|ordinary(c)||matches!(c,'\n'|'\t')){return None}
 // The admitted scalars exclude C0 U+001C–001F, the only difference
 // between Python str.strip whitespace and Rust char::is_whitespace.
 Some(Post{fields,body:rest.trim()})
}
fn checked(wire:&str,pos:Pos)->Post<'_>{parse(wire).unwrap_or_else(||fail(pos,"ValueError: frontmatter outside bounded canonical grammar"))}
fn lookup<'a>(wire:&'a str,key:&str,pos:Pos)->Scalar<'a>{
 checked(wire,pos).fields.into_iter().find_map(|(k,v)|if k==key{Some(v)}else{None}).unwrap_or_else(||fail(pos,"KeyError: frontmatter metadata key absent"))
}
pub fn content(wire:&str,pos:Pos)->String{checked(wire,pos).body.to_owned()}
pub fn count(wire:&str,pos:Pos)->i128{checked(wire,pos).fields.len() as i128}
pub fn str_at(wire:&str,key:&str,pos:Pos)->String{match lookup(wire,key,pos){Scalar::Str(v)=>v.to_owned(),_=>fail(pos,"TypeError: frontmatter metadata expected str")}}
pub fn int_at(wire:&str,key:&str,pos:Pos)->i128{match lookup(wire,key,pos){Scalar::Int(v)=>v,_=>fail(pos,"TypeError: frontmatter metadata expected int")}}
pub fn bool_at(wire:&str,key:&str,pos:Pos)->bool{match lookup(wire,key,pos){Scalar::Bool(v)=>v,_=>fail(pos,"TypeError: frontmatter metadata expected bool")}}
pub fn null_at(wire:&str,key:&str,pos:Pos){match lookup(wire,key,pos){Scalar::Null=>(),_=>fail(pos,"TypeError: frontmatter metadata expected None")}}
