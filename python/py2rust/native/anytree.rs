// Independent immutable named ancestry with real shared node identities.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Node(Rc<Inner>);
struct Inner{name:String,parent:Option<Node>,depth:usize}
#[derive(Clone)]
pub struct Path(Vec<Node>);
fn valid(s:&str)->bool{
 let b=s.as_bytes();
 (1..=32).contains(&b.len())&&b[0].is_ascii_alphabetic()&&b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_')
}
impl Node{
 pub fn new(name:&str,parent:Option<Node>,pos:Pos)->Self{
  let depth=parent.as_ref().map_or(1,|p|p.0.depth+1);
  if !valid(name)||depth>64{fail(pos,"ValueError: anytree outside bounded name or ancestry")}
  Self(Rc::new(Inner{name:name.to_owned(),parent,depth}))
 }
 pub fn name(&self)->String{self.0.name.clone()}
 pub fn same(&self,other:&Self)->bool{Rc::ptr_eq(&self.0,&other.0)}
 pub fn path(&self)->Path{
  let mut items=Vec::with_capacity(self.0.depth);let mut next=Some(self.clone());
  while let Some(node)=next{
   next=node.0.parent.clone();items.push(node);
  }
  items.reverse();Path(items)
 }
}
impl Path{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn at(&self,i:i128,pos:Pos)->Node{
  let k=if i<0{self.len()+i}else{i};
  if !(0..self.len()).contains(&k){fail(pos,"IndexError: tuple index out of range")}
  self.0[k as usize].clone()
 }
}
