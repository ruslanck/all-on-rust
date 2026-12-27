// Independent static specialization of exactly two finite f64 inputs and addition.
// No JIT, LLVM or Python runtime.
use super::py_rt::{fail,Pos};
pub fn add(a:f64,b:f64,pos:Pos)->f64{
 if !a.is_finite()||!b.is_finite(){fail(pos,"ValueError: numba outside bounded finite f64 arguments")}
 a+b
}
