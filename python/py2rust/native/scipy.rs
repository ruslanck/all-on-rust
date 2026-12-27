// Independent bounded f64 expit. Preserve pinned SciPy overflow behavior.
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
pub fn expit(v:&[f64],pos:Pos)->Values{
 if v.len()>256||v.iter().any(|x|!x.is_finite()){fail(pos,"ValueError: scipy outside bounded finite f64 array")}
 // SciPy's double loop computes this expression, not a split stable sigmoid.
 // exp(+large) becomes +inf and the reciprocal is exactly +0.0.
 Values(v.iter().map(|&x|1.0_f64/(1.0_f64+(-x).exp())).collect())
}
