// Independent bounded undirected insertion-ordered adjacency.
use super::py_rt::{fail,Pos};
use std::{cell::RefCell,rc::Rc};
#[derive(Clone)]
pub struct Graph(Rc<RefCell<State>>);
#[derive(Default)]
struct State{names:Vec<String>,adj:Vec<Vec<usize>>,calls:usize}
#[derive(Clone)]
pub struct Neighbors(Vec<String>);
fn valid(s:&str)->bool{
 let b=s.as_bytes();
 (1..=32).contains(&b.len())&&b[0].is_ascii_alphabetic()&&b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_')
}
impl Graph{
 pub fn new()->Self{Self(Rc::new(RefCell::new(State::default())))}
 pub fn len(&self)->i128{self.0.borrow().names.len() as i128}
 pub fn add_edge(&self,a:&str,b:&str,pos:Pos){
  if !valid(a)||!valid(b){fail(pos,"ValueError: networkx outside bounded node names")}
  let mut s=self.0.borrow_mut();
  let extra=usize::from(!s.names.iter().any(|n|n==a))+usize::from(a!=b&&!s.names.iter().any(|n|n==b));
  if s.calls>=256||s.names.len()+extra>64{fail(pos,"ValueError: networkx subset graph bounds exceeded")}
  s.calls+=1;
  let u=node(&mut s,a);let v=node(&mut s,b);
  if !s.adj[u].contains(&v){s.adj[u].push(v);}
  if u!=v&&!s.adj[v].contains(&u){s.adj[v].push(u);}
 }
 pub fn neighbors(&self,name:&str,pos:Pos)->Neighbors{
  if !valid(name){fail(pos,"ValueError: networkx outside bounded node names")}
  let s=self.0.borrow();
  let u=s.names.iter().position(|n|n==name).unwrap_or_else(||fail(pos,&format!("NetworkXError: The node {name} is not in the graph.")));
  Neighbors(s.adj[u].iter().map(|&v|s.names[v].clone()).collect())
 }
}
fn node(s:&mut State,name:&str)->usize{
 if let Some(i)=s.names.iter().position(|n|n==name){return i;}
 let i=s.names.len();s.names.push(name.to_owned());s.adj.push(Vec::new());i
}
impl Neighbors{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn at(&self,i:i128,pos:Pos)->String{
  let k=if i<0{self.len()+i}else{i};
  if !(0..self.len()).contains(&k){fail(pos,"IndexError: list index out of range")}
  self.0[k as usize].clone()
 }
 pub fn text(&self)->String{
  let inner=self.0.iter().map(|n|format!("'{n}'")).collect::<Vec<_>>().join(", ");
  format!("[{inner}]")
 }
}
