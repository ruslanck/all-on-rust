// A bounded single synchronous context for asgiref.local.Local.
use std::{cell::RefCell,collections::BTreeMap,rc::Rc};
use super::py_rt::{fail,Pos};
#[derive(Clone,Debug,PartialEq,Eq)]
pub enum LocalValue {Int(i128),Bool(bool),Str(String),None}
impl LocalValue {
    pub fn text(&self)->String {match self {
        Self::Int(x)=>x.to_string(),Self::Bool(x)=>(if *x {"True"} else {"False"}).to_owned(),
        Self::Str(x)=>x.clone(),Self::None=>"None".to_owned(),
    }}
}
fn field_ok(field:&str)->bool {
    let b=field.as_bytes(); !b.is_empty() && b.len()<=64 && b[0].is_ascii_alphabetic()
        && b[1..].iter().all(|c|c.is_ascii_alphanumeric() || *c==b'_')
}
// Aliases share the same state only inside this one synchronous context.
#[derive(Clone)]
pub struct Local {fields:Rc<RefCell<BTreeMap<String,LocalValue>>>,_thread_critical:bool}
impl Local {
    pub fn new(thread_critical:bool)->Self {Self{fields:Rc::new(RefCell::new(BTreeMap::new())),_thread_critical:thread_critical}}
    pub fn put(&self,field:&str,value:LocalValue,pos:Pos){
        if !field_ok(field){fail(pos,"ValueError: Local field requires a public ASCII name of 1..64 bytes");}
        if matches!(&value,LocalValue::Str(x) if x.len()>4096){fail(pos,"ValueError: Local string exceeds 4096 UTF-8 bytes");}
        let mut m=self.fields.borrow_mut();
        if !m.contains_key(field) && m.len()>=32 {fail(pos,"ValueError: Local allows at most 32 fields per instance");}
        m.insert(field.to_owned(),value);
    }
    pub fn get(&self,field:&str,pos:Pos)->LocalValue{
        if !field_ok(field){fail(pos,"ValueError: Local field requires a public ASCII name of 1..64 bytes");}
        match self.fields.borrow().get(field){Some(x)=>x.clone(),None=>fail(pos,"ValueError: Local read requires a previously assigned field in this context"),}
    }
}
