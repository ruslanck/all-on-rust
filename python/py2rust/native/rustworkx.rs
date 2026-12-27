// Independent default undirected multigraph with append-only stable indices.
use super::py_rt::{fail,Pos};
use std::{cell::RefCell,rc::Rc};
#[derive(Clone)]
pub struct Graph(Rc<RefCell<State>>);
#[derive(Default)]
struct State{nodes:Vec<Option<String>>,edges:Vec<(usize,usize)>}
fn valid(s:&str)->bool{
 let b=s.as_bytes();
 (1..=32).contains(&b.len())&&b[0].is_ascii_alphabetic()&&b.iter().all(|c|c.is_ascii_alphanumeric()||*c==b'_')
}
fn convert(i:i128,pos:Pos)->usize{
 if i<0{fail(pos,"OverflowError: can't convert negative int to unsigned")}
 usize::try_from(i).unwrap_or_else(|_|fail(pos,"OverflowError: int too big to convert"))
}
impl Graph{
 pub fn new()->Self{Self(Rc::new(RefCell::new(State::default())))}
 pub fn add_node(&self,payload:Option<&str>,pos:Pos)->i128{
  if payload.is_some_and(|s|!valid(s)){fail(pos,"ValueError: rustworkx outside bounded node payload")}
  let mut s=self.0.borrow_mut();
  if s.nodes.len()>=64{fail(pos,"ValueError: rustworkx subset node limit exceeded")}
  let i=s.nodes.len();s.nodes.push(payload.map(str::to_owned));i as i128
 }
 pub fn add_edge(&self,a:i128,b:i128,pos:Pos)->i128{
  let u=convert(a,pos);let v=convert(b,pos);
  let mut s=self.0.borrow_mut();
  if u>=s.nodes.len()||v>=s.nodes.len(){fail(pos,"IndexError: One of the endpoints of the edge does not exist in graph")}
  if s.edges.len()>=256{fail(pos,"ValueError: rustworkx subset edge limit exceeded")}
  let i=s.edges.len();s.edges.push((u,v));i as i128
 }
 pub fn num_edges(&self)->i128{self.0.borrow().edges.len() as i128}
}
