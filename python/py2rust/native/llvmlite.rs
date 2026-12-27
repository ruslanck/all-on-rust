// Independent bounded width of one integer type. No LLVM IR or JIT.
use super::py_rt::{fail,Pos};
#[derive(Clone,Copy)]
pub struct IntType(u16);
impl IntType{
 pub fn width(&self)->i128{self.0 as i128}
 pub fn text(&self)->String{format!("i{}",self.0)}
}
pub fn int_type(width:i128,pos:Pos)->IntType{
 if !(1..=1024).contains(&width){fail(pos,"ValueError: llvmlite IntType outside bounded width")}
 IntType(width as u16)
}
