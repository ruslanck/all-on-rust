// Independent bounded int64 data and LSB-first validity bitmap, no Arrow runtime.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Array{data:Rc<[i64]>,valid:Rc<[u8]>}
#[derive(Clone)]
pub struct List(Rc<[Option<i64>]>);
#[derive(Clone,Copy)]
pub struct Cell(Option<i64>);
impl Array{
 pub fn len(&self)->i128{self.data.len() as i128}
 pub fn to_pylist(&self)->List{
  let cells:Vec<Option<i64>>=self.data.iter().enumerate().map(|(i,&n)|{
   if self.valid[i/8]&(1u8<<(i%8))!=0{Some(n)}else{None}
  }).collect();
  List(cells.into())
 }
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
pub fn array(v:&[Option<i128>],pos:Pos)->Array{
 if v.len()>256{fail(pos,"ValueError: pyarrow outside bounded Array length")}
 let mut data=Vec::with_capacity(v.len());let mut valid=vec![0u8;v.len().div_ceil(8)];
 for (i,&cell) in v.iter().enumerate(){
  if let Some(n)=cell{
   data.push(i64::try_from(n).unwrap_or_else(|_|fail(pos,"OverflowError: pyarrow outside signed64")));
   valid[i/8]|=1u8<<(i%8);
  }else{data.push(0)}
 }
 Array{data:data.into(),valid:valid.into()}
}
