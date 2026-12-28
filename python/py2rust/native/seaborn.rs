// Independent fixed versioned DEEP palette, normalized native binary64 channels.
use super::py_rt::{fail,Pos};
#[derive(Clone,Copy)]
pub struct Palette([[f64;3];3]);
fn index(v:i128,pos:Pos,message:&str)->usize{
 let n=if v<0 {v+3} else {v};
 if !(0..3).contains(&n){fail(pos,message);}
 n as usize
}
impl Palette{
 pub fn deep()->Self{
  let rgb=[[0x4c_u8,0x72,0xb0],[0xdd,0x84,0x52],[0x55,0xa8,0x68]];
  Self(rgb.map(|c|c.map(|v|f64::from(v)/255.0)))
 }
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn row_len(&self,row:i128,pos:Pos)->i128{
  self.0[index(row,pos,"IndexError: list index out of range")].len() as i128
 }
 pub fn at(&self,row:i128,col:i128,row_pos:Pos,col_pos:Pos)->f64{
  self.0[index(row,row_pos,"IndexError: list index out of range")][index(col,col_pos,"IndexError: tuple index out of range")]
 }
}
