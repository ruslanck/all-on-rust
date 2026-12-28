// Independent immutable deferred integer addition, explicit synchronous compute.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Task{input:i128,delta:i128}
impl Task{
 pub fn new(input:i128,delta:i128,pos:Pos)->Self{
  if !(-1_000_000..=1_000_000).contains(&input)||!(-1_000_000..=1_000_000).contains(&delta){
   fail(pos,"ValueError: dask outside bounded deferred integer add")
  }
  Self{input,delta}
 }
 pub fn compute(&self)->i128{self.input+self.delta}
}
