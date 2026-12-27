// Independent checked single parameter projection. No SQL interpreter or database.
use super::py_rt::{fail,Pos};
#[derive(Clone,Copy)]
pub struct Rows(i64);
#[derive(Clone,Copy)]
pub struct Row(i64);
fn index(n:i128,pos:Pos,tuple:bool){
 if isize::try_from(n).is_err(){fail(pos,"IndexError: cannot fit 'int' into an index-sized integer")}
 if n!=0&&n != -1{fail(pos,if tuple{"IndexError: tuple index out of range"}else{"IndexError: list index out of range"})}
}
impl Rows{
 pub fn len(&self)->i128{1}
 pub fn text(&self)->String{format!("[({},)]",self.0)}
 pub fn at(&self,n:i128,pos:Pos)->Row{index(n,pos,false);Row(self.0)}
 pub fn cells(self)->impl Iterator<Item=Row>{std::iter::once(Row(self.0))}
}
impl Row{
 pub fn len(&self)->i128{1}
 pub fn text(&self)->String{format!("({},)",self.0)}
 pub fn at(&self,n:i128,pos:Pos)->i128{index(n,pos,true);self.0 as i128}
 pub fn cells(self)->impl Iterator<Item=i128>{std::iter::once(self.0 as i128)}
}
pub fn select(db:&str,sql:&str,n:i128,pos:Pos)->Rows{
 if db!=":memory:"||sql!="SELECT ?"{fail(pos,"ValueError: duckdb outside bounded literal parameter projection")}
 Rows(i64::try_from(n).unwrap_or_else(|_|fail(pos,"OverflowError: duckdb outside signed64")))
}
