// Independent bounded integral binary64 named-axis mean projection.
use super::py_rt::{fail,Pos};
pub fn mean(data:&[i64],pos:Pos)->f64{
 if !(1..=256).contains(&data.len())||data.iter().any(|&v|!(-1_000_000..=1_000_000).contains(&v)){
  fail(pos,"ValueError: xarray outside bounded finite integral float64 list")
 }
 let total:i64=data.iter().sum();
 (total as f64)/(data.len() as f64)
}
