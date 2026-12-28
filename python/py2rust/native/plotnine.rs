// Bounded plotnine aes mapping: two identifier strings, fixed insertion order.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Mapping { x:String, y:String }
fn identifier(s:&str)->bool {
 let b=s.as_bytes(); !b.is_empty() && b.len()<=64
  && (b[0].is_ascii_alphabetic() || b[0]==b'_')
  && b[1..].iter().all(|c|c.is_ascii_alphanumeric() || *c==b'_')
}
impl Mapping {
 pub fn new(x:&str,y:&str,pos:Pos)->Self {
  if !identifier(x)||!identifier(y){fail(pos,"plotnine: identifier outside bounded subset");}
  Self{x:x.to_owned(),y:y.to_owned()}
 }
 pub fn len(&self)->i128 {2}
 pub fn at(&self,key:&str,pos:Pos)->String {
  match key {"x"=>self.x.clone(), "y"=>self.y.clone(), _=>fail(pos,"KeyError: unknown plotnine aesthetic")}
 }
 pub fn text(&self)->String {format!("{{'x': '{}', 'y': '{}'}}",self.x,self.y)}
}
