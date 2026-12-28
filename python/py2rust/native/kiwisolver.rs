// Independent native solver for one required equality x == integral bounded constant.
use super::py_rt::{fail,Pos};
use std::{cell::Cell,rc::Rc};
#[derive(Clone)]
pub struct Variable { value: Rc<Cell<f64>> }
impl Variable {
    pub fn new(name:&str,pos:Pos)->Self {
        let mut bytes=name.bytes();
        if name.len()>64 || !bytes.next().is_some_and(|b|b.is_ascii_alphabetic())
            || bytes.any(|b|!(b.is_ascii_alphanumeric()||b==b'_')) {
            fail(pos,"kiwisolver: variable name outside bounded subset");
        }
        Self{value:Rc::new(Cell::new(0.0))}
    }
    pub fn value(&self)->f64 { self.value.get() }
}
// Required equality has unique feasible solution x=c; adding the equation
// changes solver state, but must not publish the external variable until update.
pub struct Solver { constraint:Option<(Variable,f64)> }
impl Solver {
    pub fn new()->Self { Self{constraint:None} }
    pub fn add_constraint(&mut self,variable:&Variable,c:f64,pos:Pos) {
        if self.constraint.is_some() || !c.is_finite() || c.abs()>1_000_000.0 || c.fract()!=0.0 {
            fail(pos,"kiwisolver: equation outside bounded one-constraint subset");
        }
        self.constraint=Some((variable.clone(),c));
    }
    pub fn update_variables(&self,pos:Pos) {
        match &self.constraint { Some((v,c))=>v.value.set(*c), None=>fail(pos,"kiwisolver: no equation in bounded solver") }
    }
}
