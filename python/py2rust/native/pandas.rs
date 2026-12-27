// Independent bounded nullable signed64 Series and skip-null wrapping sum.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Series(Rc<[Option<i64>]>);
#[derive(Clone,Copy)]
pub struct Scalar(i64);
impl Series{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn sum(&self)->Scalar{
  Scalar(self.0.iter().flatten().fold(0_i64,|acc,&v|acc.wrapping_add(v)))
 }
}
impl Scalar{
 pub fn text(&self)->String{self.0.to_string()}
 pub fn integer(&self)->i128{self.0 as i128}
 pub fn truth(&self)->bool{self.0!=0}
}
pub fn series(v:&[Option<i128>],pos:Pos)->Series{
 if v.len()>256{fail(pos,"ValueError: pandas outside bounded Series length")}
 let data:Vec<Option<i64>>=v.iter().map(|n|n.map(|x|i64::try_from(x).unwrap_or_else(|_|fail(pos,"OverflowError: pandas outside signed64")))).collect();
 Series(data.into())
}
