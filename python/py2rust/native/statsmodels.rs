// Independent bounded weighted mean of exact integral-valued binary64 data.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Stats{mean:f64}
impl Stats{
 pub fn mean(&self)->f64{self.mean}
}
pub fn new(data:&[f64],weights:&[f64],pos:Pos)->Stats{
 if !(1..=256).contains(&data.len())||data.len()!=weights.len()
    ||data.iter().any(|x|!x.is_finite()||x.abs()>1_000_000.0||x.fract()!=0.0)
    ||weights.iter().any(|x|!x.is_finite()||*x<1.0||*x>1_000_000.0||x.fract()!=0.0){
  fail(pos,"ValueError: statsmodels outside bounded finite integral float64 data and positive weights")
 }
 // Every product, sum and weight sum is exactly representable in i64 and f64.
 // Pinned one-element dot preserves negative zero, longer exact zero sums are +0.
 if data.len()==1{return Stats{mean:data[0]};}
 let mut numerator=0_i64;let mut denominator=0_i64;
 for (&x,&w) in data.iter().zip(weights){
  numerator+=(x as i64)*(w as i64);denominator+=w as i64;
 }
 Stats{mean:(numerator as f64)/(denominator as f64)}
}
