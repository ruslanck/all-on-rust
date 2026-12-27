// Independent bounded insertion-ordered rooted tree and shared immutable nodes.
use super::py_rt::{fail,Pos};
use std::{cell::RefCell,rc::Rc};
#[derive(Clone)]
pub struct Tree(Rc<RefCell<State>>);
#[derive(Default)]
struct State{nodes:Vec<Node>,adj:Vec<Vec<usize>>}
#[derive(Clone)]
pub struct Node(Rc<Inner>);
struct Inner{tag:String,ident:String}
#[derive(Clone)]
pub struct Children(Vec<Node>);
fn valid(s:&str)->bool{
 let b=s.as_bytes();
 (1..=32).contains(&b.len())&&b[0].is_ascii_alphabetic()&&b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_')
}
fn lookup(s:&State,id:&str)->Option<usize>{s.nodes.iter().position(|n|n.0.ident==id)}
impl Tree{
 pub fn new()->Self{Self(Rc::new(RefCell::new(State::default())))}
 pub fn len(&self)->i128{self.0.borrow().nodes.len() as i128}
 pub fn create_node(&self,tag:&str,id:&str,parent:Option<&str>,pos:Pos)->Node{
  if !valid(tag)||!valid(id)||parent.is_some_and(|x|!valid(x)){fail(pos,"ValueError: treelib outside bounded tag or identifier")}
  let mut s=self.0.borrow_mut();
  if lookup(&s,id).is_some(){fail(pos,&format!("DuplicatedNodeIdError: Can't create node with ID '{id}'"))}
  let p=match parent{
   None=>{if !s.nodes.is_empty(){fail(pos,"MultipleRootError: A tree takes one root merely.")}None},
   Some(x)=>Some(lookup(&s,x).unwrap_or_else(||fail(pos,&format!("NodeIDAbsentError: Parent node '{x}' is not in the tree"))))
  };
  if s.nodes.len()>=64{fail(pos,"ValueError: treelib subset node limit exceeded")}
  let i=s.nodes.len();let node=Node(Rc::new(Inner{tag:tag.to_owned(),ident:id.to_owned()}));
  s.nodes.push(node.clone());s.adj.push(Vec::new());
  if let Some(p)=p{s.adj[p].push(i);}
  node
 }
 pub fn children(&self,id:&str,pos:Pos)->Children{
  if !valid(id){fail(pos,"ValueError: treelib outside bounded identifier")}
  let s=self.0.borrow();
  let i=lookup(&s,id).unwrap_or_else(||fail(pos,&format!("NodeIDAbsentError: Node '{id}' is not in the tree")));
  Children(s.adj[i].iter().map(|&j|s.nodes[j].clone()).collect())
 }
}
impl Node{
 pub fn tag(&self)->String{self.0.tag.clone()}
 pub fn identifier(&self)->String{self.0.ident.clone()}
 pub fn same(&self,other:&Self)->bool{Rc::ptr_eq(&self.0,&other.0)}
}
impl Children{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn at(&self,i:i128,pos:Pos)->Node{
  let k=if i<0{self.len()+i}else{i};
  if !(0..self.len()).contains(&k){fail(pos,"IndexError: list index out of range")}
  self.0[k as usize].clone()
 }
}
