// Independent bounded default StandardScaler training and transformation.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Matrix{data:Vec<f64>,rows:usize,cols:usize}
fn index(i:i128,n:usize,axis:u8,pos:Pos)->usize{
 let k=if i<0{(n as i128)+i}else{i};
 if !(0..(n as i128)).contains(&k){
  fail(pos,&format!("IndexError: index {i} is out of bounds for axis {axis} with size {n}"))
 }
 k as usize
}
impl Matrix{
 pub fn len(&self)->i128{self.rows as i128}
 pub fn shape(&self,axis:i128,pos:Pos)->i128{
  match axis{0|-2=>self.rows as i128,1|-1=>self.cols as i128,_=>fail(pos,"IndexError: tuple index out of range")}
 }
 pub fn at(&self,row:i128,col:i128,pos:Pos)->f64{
  self.data[index(row,self.rows,0,pos)*self.cols+index(col,self.cols,1,pos)]
 }
}
pub fn transform(train:&[f64],train_rows:usize,cols:usize,test:&[f64],test_rows:usize,pos:Pos)->Matrix{
 if !(1..=16).contains(&train_rows)||!(1..=16).contains(&test_rows)||!(1..=8).contains(&cols)
   ||train.len()!=train_rows*cols||test.len()!=test_rows*cols
   ||train.iter().chain(test).any(|x|!x.is_finite()||x.abs()>1_000_000.0||x.fract()!=0.0){
  fail(pos,"ValueError: sklearn outside bounded finite integral float64 rectangular matrices")
 }
 // For these bounds all integer sums and products fit both i64 and exactly representable f64.
 let n=train_rows as i64;let mut mean=[0_f64;8];let mut scale=[1_f64;8];
 for j in 0..cols{
  let mut total=0_i64;let mut squares=0_i64;
  for i in 0..train_rows{let v=train[i*cols+j] as i64;total+=v;squares+=v*v;}
  mean[j]=(total as f64)/(n as f64);
  let numerator=n*squares-total*total;
  if numerator>0{scale[j]=((numerator as f64)/((n*n) as f64)).sqrt();}
 }
 let mut data=Vec::with_capacity(test.len());
 for i in 0..test_rows{for j in 0..cols{data.push((test[i*cols+j]-mean[j])/scale[j]);}}
 Matrix{data,rows:test_rows,cols}
}
