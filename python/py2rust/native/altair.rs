// Independent bounded named-inline-data point specification for Vega-Lite 6.4.1.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Spec{
 schema:&'static str,mark:&'static str,width:i128,height:i128,name:String,rows:Vec<[i128;2]>
}
impl Spec{
 pub fn point(name:&str,rows:&[[i128;2]],pos:Pos)->Self{
  let b=name.as_bytes();
  if b.is_empty()||b.len()>32||!(b[0].is_ascii_alphabetic()||b[0]==b'_')
   ||!b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_')||rows.len()>64
   ||rows.iter().flatten().any(|v|!(-1_000_000..=1_000_000).contains(v)){
   fail(pos,"ValueError: altair outside bounded named point spec")
  }
  Self{schema:"https://vega.github.io/schema/vega-lite/v6.4.1.json",mark:"point",width:300,height:300,
       name:name.to_owned(),rows:rows.to_vec()}
 }
 pub fn schema(&self)->String{self.schema.to_owned()}
 pub fn mark(&self)->String{self.mark.to_owned()}
 pub fn width(&self)->i128{self.width}
 pub fn height(&self)->i128{self.height}
 pub fn name(&self)->String{self.name.clone()}
 pub fn length(&self)->i128{4}
 pub fn rows(&self)->i128{self.rows.len() as i128}
 pub fn at(&self,index:i128,field:usize,pos:Pos)->i128{
  let n=self.rows();let i=if index<0{index+n}else{index};
  if i<0||i>=n{fail(pos,"IndexError: list index out of range")}
  if field>1{fail(pos,"KeyError: unknown altair row field")}
  self.rows[i as usize][field]
 }
}
