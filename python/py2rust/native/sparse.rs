// Independent default zero-fill signed64 coordinate sparse reconstruction.
use super::py_rt::{fail,Pos};
struct Coo{entries:Vec<(usize,usize,i64)>,height:usize,width:usize}
#[derive(Clone)]
pub struct Dense{data:Vec<i64>,height:usize,width:usize}
fn index(i:i128,n:usize,axis:u8,pos:Pos)->usize{
 let k=if i<0{(n as i128)+i}else{i};
 if !(0..(n as i128)).contains(&k){
  fail(pos,&format!("IndexError: index {i} is out of bounds for axis {axis} with size {n}"))
 }
 k as usize
}
impl Coo{
 fn from_dense(data:&[i64],height:usize,width:usize,pos:Pos)->Self{
  if !(1..=16).contains(&height)||!(1..=16).contains(&width)||data.len()!=height*width{
   fail(pos,"ValueError: sparse outside bounded int64 rectangular literal")
  }
  let entries=data.iter().enumerate().filter_map(|(i,&v)|if v!=0{Some((i/width,i%width,v))}else{None}).collect();
  Self{entries,height,width}
 }
 fn todense(self)->Dense{
  let mut data=vec![0_i64;self.height*self.width];
  for (row,col,value) in self.entries{data[row*self.width+col]=value;}
  Dense{data,height:self.height,width:self.width}
 }
}
impl Dense{
 pub fn len(&self)->i128{self.height as i128}
 pub fn shape(&self,axis:i128,pos:Pos)->i128{
  match axis{0|-2=>self.height as i128,1|-1=>self.width as i128,_=>fail(pos,"IndexError: tuple index out of range")}
 }
 pub fn at(&self,row:i128,col:i128,pos:Pos)->i128{
  self.data[index(row,self.height,0,pos)*self.width+index(col,self.width,1,pos)] as i128
 }
}
pub fn roundtrip(data:&[i64],height:usize,width:usize,pos:Pos)->Dense{
 Coo::from_dense(data,height,width,pos).todense()
}
