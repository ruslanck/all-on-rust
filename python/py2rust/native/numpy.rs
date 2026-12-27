// Independent bounded flat int64 array, canonical one-field shape, wrapping sum.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Array(Rc<[i64]>);
#[derive(Clone,Copy)]
pub struct Shape(i128);
#[derive(Clone,Copy)]
pub struct Scalar(i64);
impl Array{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn shape(&self)->Shape{Shape(self.len())}
 pub fn sum(&self)->Scalar{Scalar(self.0.iter().fold(0_i64,|acc,&v|acc.wrapping_add(v)))}
}
impl Shape{
 pub fn len(&self)->i128{1}
 pub fn text(&self)->String{format!("({},)",self.0)}
 pub fn at(&self,index:i128,pos:Pos)->i128{
  if isize::try_from(index).is_err(){fail(pos,"IndexError: cannot fit 'int' into an index-sized integer")}
  match index{0|-1=>self.0,_=>fail(pos,"IndexError: tuple index out of range")}
 }
}
impl Scalar{
 pub fn text(&self)->String{self.0.to_string()}
 pub fn integer(&self)->i128{self.0 as i128}
 pub fn truth(&self)->bool{self.0!=0}
}
pub fn array(v:&[i128],pos:Pos)->Array{
 if v.len()>256{fail(pos,"ValueError: numpy outside bounded array length")}
 let data:Vec<i64>=v.iter().map(|&n|i64::try_from(n).unwrap_or_else(|_|fail(pos,"OverflowError: numpy outside signed64"))).collect();
 Array(data.into())
}
