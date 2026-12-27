// Independent bounded sequential f64 nanmean, no Bottleneck runtime.
use super::py_rt::{fail,Pos};
const CANONICAL_NAN:u64=0x7ff8_0000_0000_0000;
pub fn nanmean(v:&[f64],pos:Pos)->f64{
 if v.len()>256||v.iter().any(|x|!x.is_finite()&&x.to_bits()!=CANONICAL_NAN){
  fail(pos,"ValueError: bottleneck outside bounded finite f64 and canonical NaN array")
 }
 // The pinned contiguous 1D f64 reduction accumulates in input order,
 // starting from positive zero, then divides the non-NaN count once.
 let mut sum=0.0_f64;let mut count=0_u32;
 for &x in v{
  if !x.is_nan(){sum+=x;count+=1}
 }
 if count==0{f64::from_bits(CANONICAL_NAN)}else{sum/(count as f64)}
}
