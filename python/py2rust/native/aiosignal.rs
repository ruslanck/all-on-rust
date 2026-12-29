// Single bounded receiver, frozen state, actual native async invocation.
// Not a general signal/list implementation; no sockets or Python runtime.
use std::future::Future;
use super::py_rt::{fail,Pos};

pub struct Signal<F> {
    _owner: String,
    receiver: Option<F>,
    frozen: bool,
}
impl<F> Signal<F>{
    pub fn new(owner:&str,pos:Pos)->Self{
        if owner.len()>128 || !owner.bytes().all(|x|(32..=126).contains(&x)) {
            fail(pos,"ValueError: aiosignal owner outside supported ASCII range");
        }
        Self{_owner:owner.to_owned(),receiver:None,frozen:false}
    }
    pub fn len(&self)->usize{usize::from(self.receiver.is_some())}
    pub fn frozen(&self)->bool{self.frozen}
    pub fn freeze(&mut self){self.frozen=true;}
    pub fn append(&mut self,receiver:F,pos:Pos){
        if self.frozen{fail(pos,"RuntimeError: Cannot modify frozen list.");}
        if self.receiver.is_some(){fail(pos,"ValueError: aiosignal permits one receiver");}
        self.receiver=Some(receiver);
    }
    pub async fn send<T>(&self,value:i128,pos:Pos)
    where F: Fn(i128)->T, T:Future<Output=()>{
        if !self.frozen {fail(pos,"RuntimeError: Cannot send non-frozen signal.");}
        if !(-1000000..=1000000).contains(&value){fail(pos,"ValueError: aiosignal value outside supported range");}
        if let Some(receiver)=&self.receiver {receiver(value).await;}
    }
}
