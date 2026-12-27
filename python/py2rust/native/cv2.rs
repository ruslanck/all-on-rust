// Independent bounded uint8 channel permutation.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Rgb{data:Vec<u8>,height:usize,width:usize}
fn index(i:i128,n:usize,axis:u8,pos:Pos)->usize{
 let k=if i<0{(n as i128)+i}else{i};
 if !(0..(n as i128)).contains(&k){
  fail(pos,&format!("IndexError: index {i} is out of bounds for axis {axis} with size {n}"))
 }
 k as usize
}
impl Rgb{
 pub fn len(&self)->i128{self.height as i128}
 pub fn shape(&self,axis:i128,pos:Pos)->i128{
  match axis{0|-3=>self.height as i128,1|-2=>self.width as i128,2|-1=>3,_=>fail(pos,"IndexError: tuple index out of range")}
 }
 pub fn at(&self,row:i128,col:i128,channel:i128,pos:Pos)->i128{
  self.data[(index(row,self.height,0,pos)*self.width+index(col,self.width,1,pos))*3+index(channel,3,2,pos)] as i128
 }
}
pub fn cvt_color(data:&[u8],height:usize,width:usize,pos:Pos)->Rgb{
 if !(1..=16).contains(&height)||!(1..=16).contains(&width)||data.len()!=height*width*3{
  fail(pos,"ValueError: cv2 outside bounded uint8 BGR literal")
 }
 let mut rgb=Vec::with_capacity(data.len());
 for bgr in data.chunks_exact(3){
  rgb.extend_from_slice(&[bgr[2],bgr[1],bgr[0]]);
 }
 Rgb{data:rgb,height,width}
}
