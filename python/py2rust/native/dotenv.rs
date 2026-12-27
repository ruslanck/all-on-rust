// Independent bounded in-memory key/value parser. No environment or I/O access.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Map(Rc<[(String,String)]>);
impl Map{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn keys(self)->impl Iterator<Item=String>{(0..self.0.len()).map(move|i|self.0[i].0.clone())}
 pub fn at(&self,k:&str,pos:Pos)->String{
  if !key(k){fail(pos,"ValueError: dotenv outside bounded key")}
  self.0.iter().find(|(name,_)|name==k).map(|(_,v)|v.clone()).unwrap_or_else(||fail(pos,&format!("KeyError: '{k}'")))
 }
 pub fn text(&self)->String{
  if self.0.is_empty(){return String::from("OrderedDict()")}
  let mut out=String::from("OrderedDict({");
  for (i,(k,v)) in self.0.iter().enumerate(){
   if i!=0{out.push_str(", ")}
   out.push('\'');out.push_str(k);out.push_str("': '");out.push_str(v);out.push('\'');
  }
  out.push_str("})");out
 }
}
fn key(k:&str)->bool{
 let b=k.as_bytes();
 (1..=32).contains(&b.len())&&b[0].is_ascii_uppercase()
 &&b[1..].iter().all(|c|c.is_ascii_uppercase()||c.is_ascii_digit()||*c==b'_')
}
fn valid_value(v:&str)->bool{
 v.len()<=64&&v.bytes().all(|c|c.is_ascii_alphanumeric()||matches!(c,b'_'|b'.'|b':'|b'/'|b'@'|b'+'|b'-'))
}
fn parse(s:&str)->Option<Vec<(String,String)>>{
 if s.len()>4096||!s.is_ascii(){return None}
 let mut out:Vec<(String,String)>=Vec::new();
 for (i,raw) in s.split_inclusive('\n').enumerate(){
  if i>=32{return None}
  let line=if let Some(l)=raw.strip_suffix('\n'){l.strip_suffix('\r').unwrap_or(l)}else{raw};
  let (k,v)=line.split_once('=')?;
  if !key(k)||!valid_value(v){return None}
  if let Some((_,old))=out.iter_mut().find(|(name,_)|name==k){*old=v.to_owned()}
  else{out.push((k.to_owned(),v.to_owned()))}
 }
 Some(out)
}
pub fn values(s:&str,pos:Pos)->Map{
 Map(parse(s).unwrap_or_else(||fail(pos,"ValueError: dotenv outside bounded assignments")).into())
}
