// Independent bounded sequential task array, no runtime callback or scheduler.
use super::py_rt::{fail,IntList,Pos};
struct Task{input:i128,delta:i128}
impl Task{
 fn run(self)->i128{self.input+self.delta}
}
pub fn sequential(inputs:&[i128],delta:i128,pos:Pos)->IntList{
 if inputs.len()>256||!(-1_000_000..=1_000_000).contains(&delta)||inputs.iter().any(|x|!(-1_000_000..=1_000_000).contains(x)){
  fail(pos,"ValueError: joblib outside bounded sequential integer add tasks")
 }
 let tasks:Vec<Task>=inputs.iter().map(|&input|Task{input,delta}).collect();
 IntList::new(tasks.into_iter().map(Task::run).collect())
}
