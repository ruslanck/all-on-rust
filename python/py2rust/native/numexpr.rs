// Independent finite-input f64 pairwise addition. No expression engine.
use super::py_rt::{fail,Pos};
pub struct Values(Vec<f64>);
impl Values{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn shape(&self,axis:i128,pos:Pos)->i128{
  match axis{0|-1=>self.len(),_=>fail(pos,"IndexError: tuple index out of range")}
 }
 pub fn at(&self,index:i128,pos:Pos)->f64{
  if isize::try_from(index).is_err(){fail(pos,"IndexError: only integers, slices (`:`), ellipsis (`...`), numpy.newaxis (`None`) and integer or boolean arrays are valid indices")}
  let n=self.len();let i=if index<0{n+index}else{index};
  if !(0..n).contains(&i){fail(pos,&format!("IndexError: index {index} is out of bounds for axis 0 with size {n}"))}
  self.0[i as usize]
 }
}
pub fn evaluate(expression:&str,a:&[f64],b:&[f64],pos:Pos)->Values{
 if expression!="a + b"||a.len()!=b.len()||a.len()>256||a.iter().chain(b).any(|x|!x.is_finite()){
  fail(pos,"ValueError: numexpr outside bounded equal finite f64 pairwise addition")
 }
 // IEEE binary64: preserve signed zero, subnormal and overflow to infinity.
 Values(a.iter().zip(b).map(|(&x,&y)|x+y).collect())
}
