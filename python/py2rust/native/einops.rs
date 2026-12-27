// Independent bounded signed64 rectangular transpose.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Matrix{data:Vec<i64>,height:usize,width:usize}
fn index(i:i128,n:usize,axis:u8,pos:Pos)->usize{
 let k=if i<0{(n as i128)+i}else{i};
 if !(0..(n as i128)).contains(&k){
  fail(pos,&format!("IndexError: index {i} is out of bounds for axis {axis} with size {n}"))
 }
 k as usize
}
impl Matrix{
 pub fn len(&self)->i128{self.height as i128}
 pub fn shape(&self,axis:i128,pos:Pos)->i128{
  match axis{0|-2=>self.height as i128,1|-1=>self.width as i128,_=>fail(pos,"IndexError: tuple index out of range")}
 }
 pub fn at(&self,row:i128,col:i128,pos:Pos)->i128{
  self.data[index(row,self.height,0,pos)*self.width+index(col,self.width,1,pos)] as i128
 }
}
pub fn transpose(data:&[i64],height:usize,width:usize,pos:Pos)->Matrix{
 if !(1..=16).contains(&height)||!(1..=16).contains(&width)||data.len()!=height*width{
  fail(pos,"ValueError: einops outside bounded int64 rectangular literal")
 }
 let mut transposed=Vec::with_capacity(data.len());
 for col in 0..width{
  for row in 0..height{transposed.push(data[row*width+col]);}
 }
 Matrix{data:transposed,height:width,width:height}
}
