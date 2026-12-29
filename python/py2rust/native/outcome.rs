// Single-use owned outcome data with preserved exception identity.
// Limited to validated values and ValueError/AlreadyUsedError.
use std::rc::Rc;
use super::py_rt::{fail,Pos};
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Kind { ValueError, AlreadyUsedError }
#[derive(Clone)]
pub struct Exception { kind: Kind, message: String }
pub type Error = Rc<Exception>;
pub fn exception(message: &str, pos:Pos)->Error {
    if message.len()>128 || !message.bytes().all(|b|(32..=126).contains(&b)) {
        fail(pos,"ValueError: outcome exception message outside supported ASCII bounds");
    }
    Rc::new(Exception{kind:Kind::ValueError,message:message.to_owned()})
}
impl Exception {
    pub fn kind(&self)->Kind {self.kind}
    pub fn message(&self)->String {self.message.clone()}
}
pub fn is_same(left:&Error,right:&Error)->bool {Rc::ptr_eq(left,right)}
pub fn terminate(error:&Error,pos:Pos)->! {
    match error.kind {
        Kind::ValueError => {
            if error.message.is_empty() {fail(pos,"ValueError")}
            fail(pos,&format!("ValueError: {}",error.message))
        }
        Kind::AlreadyUsedError => fail(pos,"outcome.AlreadyUsedError")
    }
}
pub enum Value { Int(i128), Text(String), Bool(bool), None }
impl Value {
    pub fn int(value:i128,pos:Pos)->Self {
        if !(-1000000..=1000000).contains(&value){fail(pos,"ValueError: outcome int outside supported bounds")}
        Self::Int(value)
    }
    pub fn text(value:&str,pos:Pos)->Self {
        if value.len()>128 || !value.bytes().all(|b|(32..=126).contains(&b)){
            fail(pos,"ValueError: outcome text outside supported ASCII bounds");
        }
        Self::Text(value.to_owned())
    }
    pub fn display(&self)->String {
        match self {Self::Int(n)=>n.to_string(),Self::Text(s)=>s.clone(),Self::Bool(b)=>if *b{"True"}else{"False"}.to_owned(),Self::None=>"None".to_owned()}
    }
}
pub struct Outcome { pending:Option<Result<Value,Error>> }
impl Outcome {
    pub fn value(value:Value)->Self {Self{pending:Some(Ok(value))}}
    pub fn error(error:Error)->Self {Self{pending:Some(Err(error))}}
    pub fn unwrap(&mut self)->Result<Value,Error>{
        self.pending.take().unwrap_or_else(||Err(Rc::new(Exception{kind:Kind::AlreadyUsedError,message:String::new()})))
    }
}
