// Independent default undirected ring degree projection.
use super::py_rt::{fail,IntList,Pos};
pub fn ring_degree(n:usize,pos:Pos)->IntList{
 if !(3..=256).contains(&n){fail(pos,"ValueError: igraph outside bounded ring vertex count")}
 let mut degree=vec![0_i128;n];
 for u in 0..n{
  let v=(u+1)%n;
  degree[u]+=1;degree[v]+=1;
 }
 IntList::new(degree)
}
