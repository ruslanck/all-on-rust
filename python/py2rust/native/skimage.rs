// Independent bounded linear RGB-to-gray projection (float64, default channels).
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Gray{data:Vec<f64>,height:usize,width:usize}
fn index(i:i128,n:usize,axis:u8,pos:Pos)->usize{
 let k=if i<0{(n as i128)+i}else{i};
 if !(0..(n as i128)).contains(&k){
  fail(pos,&format!("IndexError: index {i} is out of bounds for axis {axis} with size {n}"))
 }
 k as usize
}
impl Gray{
 pub fn len(&self)->i128{self.height as i128}
 pub fn shape(&self,axis:i128,pos:Pos)->i128{
  match axis{0|-2=>self.height as i128,1|-1=>self.width as i128,_=>fail(pos,"IndexError: tuple index out of range")}
 }
 pub fn at(&self,row:i128,col:i128,pos:Pos)->f64{
  self.data[index(row,self.height,0,pos)*self.width+index(col,self.width,1,pos)]
 }
}
pub fn rgb2gray(data:&[f64],height:usize,width:usize,pos:Pos)->Gray{
 if !(1..=16).contains(&height)||!(1..=16).contains(&width)||data.len()!=height*width*3
   ||data.iter().any(|x|*x!=0.0&&(!x.is_finite()||*x<f64::MIN_POSITIVE||*x>1.0)){
  fail(pos,"ValueError: skimage outside bounded normal finite float64 RGB literal")
 }
 let mut gray=Vec::with_capacity(height*width);
 for rgb in data.chunks_exact(3){
  let y=(rgb[0]*0.2125_f64+rgb[1]*0.7154_f64)+rgb[2]*0.0721_f64;
  gray.push(if y==0.0{0.0}else{y});
 }
 Gray{data:gray,height,width}
}
