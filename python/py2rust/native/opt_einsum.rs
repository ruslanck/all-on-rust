// Independent bounded integral binary64 dot product.
use super::py_rt::{fail,Pos};
fn valid(v:f64)->bool{v.is_finite()&&v.fract()==0.0&&(-1_000_000.0..=1_000_000.0).contains(&v)}
pub fn dot(a:&[f64],b:&[f64],pos:Pos)->f64{
 if a.len()!=b.len()||a.len()>256||a.iter().chain(b).any(|&v|!valid(v)){
  fail(pos,"ValueError: opt_einsum outside bounded equal integral float64 lists")
 }
 if a.len()==1{return a[0]*b[0];}
 let total:i64=a.iter().zip(b).map(|(&x,&y)|(x as i64)*(y as i64)).sum();
 total as f64
}
