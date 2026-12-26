// Bounded local registry for the tested referencing 0.37.0 subset.
// All resources already exist as literal data; no network, crawl or hooks.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub enum Scalar<'a> {
    Int(i128),
    Bool(bool),
    Text(&'a str),
    Null,
}
pub struct Object<'a>(&'a [(&'a str, Scalar<'a>)]);
impl<'a> Object<'a> {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    fn get(&self, key: &str, pos: Pos) -> Scalar<'a> {
        self.0.iter().find(|(k,_)| *k == key).map(|(_,v)| *v)
            .unwrap_or_else(|| fail(pos, "referencing missing resource field"))
    }
    pub fn int_at(&self,key:&str,pos:Pos)->i128 {
        match self.get(key,pos) {Scalar::Int(n)=>n,_=>fail(pos,"referencing field is not int")}
    }
    pub fn bool_at(&self,key:&str,pos:Pos)->bool {
        match self.get(key,pos) {Scalar::Bool(n)=>n,_=>fail(pos,"referencing field is not bool")}
    }
    pub fn str_at(&self,key:&str,pos:Pos)->String {
        match self.get(key,pos) {Scalar::Text(n)=>n.to_owned(),_=>fail(pos,"referencing field is not str")}
    }
    pub fn null_at(&self,key:&str,pos:Pos) {
        match self.get(key,pos) {Scalar::Null=>(),_=>fail(pos,"referencing field is not null")}
    }
}
pub fn contents<'a>(entries:&'a [(&'a str, &'a [(&'a str, Scalar<'a>)])], uri:&str,pos:Pos)->Object<'a> {
    let normalized=uri.trim_end_matches('#');
    // Registry.with_resource replaces the most recent equal normalized URI.
    // Reverse lookup is equivalent to an immutable local map for this chain.
    entries.iter().rev().find(|(k,_)|k.trim_end_matches('#')==normalized)
        .map(|(_,value)|Object(value)).unwrap_or_else(||fail(pos,"referencing unknown local URI"))
}
