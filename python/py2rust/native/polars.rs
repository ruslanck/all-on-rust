// Independent bounded nullable signed64 Series, skip-null wrapping sum, snapshot list.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Series(Rc<[Option<i64>]>);
#[derive(Clone)]
pub struct List(Rc<[Option<i64>]>);
#[derive(Clone,Copy)]
pub struct Cell(Option<i64>);
impl Series{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn sum(&self)->i128{self.0.iter().flatten().fold(0_i64,|acc,&v|acc.wrapping_add(v)) as i128}
 pub fn to_list(&self)->List{List(self.0.clone())}
}
impl List{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn text(&self)->String{
  let mut out=String::from("[");
  for (i,&v) in self.0.iter().enumerate(){if i!=0{out.push_str(", ")}out.push_str(&Cell(v).text())}
  out.push(']');out
 }
 pub fn cells(self)->impl Iterator<Item=Cell>{(0..self.0.len()).map(move|i|Cell(self.0[i]))}
 pub fn at(&self,index:i128,pos:Pos)->Cell{
  if isize::try_from(index).is_err(){fail(pos,"IndexError: cannot fit 'int' into an index-sized integer")}
  let n=self.len();let i=if index<0{n+index}else{index};
  if !(0..n).contains(&i){fail(pos,"IndexError: list index out of range")}
  Cell(self.0[i as usize])
 }
}
impl Cell{
 pub fn text(&self)->String{self.0.map(|x|x.to_string()).unwrap_or_else(||String::from("None"))}
 pub fn is_none(&self)->bool{self.0.is_none()}
 pub fn integer(&self,pos:Pos)->i128{
  self.0.map(|x|x as i128).unwrap_or_else(||fail(pos,"TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'"))
 }
 pub fn truth(&self)->bool{self.0.is_some_and(|x|x!=0)}
}
pub fn series(v:&[Option<i128>],pos:Pos)->Series{
 if v.len()>256{fail(pos,"ValueError: polars outside bounded Series length")}
 let data:Vec<Option<i64>>=v.iter().map(|n|n.map(|x|i64::try_from(x).unwrap_or_else(|_|fail(pos,"OverflowError: polars outside signed64")))).collect();
 Series(data.into())
}
