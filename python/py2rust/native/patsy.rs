// Bounded numeric single-column design matrix; no Python or NumPy runtime.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Matrix(Vec<[f64;2]>);
fn index(i:i64,n:usize,axis:u8,pos:Pos)->usize {
    let j=i128::from(i);
    let k=if j<0 {n as i128+j} else {j};
    if !(0..n as i128).contains(&k) {
        fail(pos,&format!("IndexError: index {i} is out of bounds for axis {axis} with size {n}"));
    }
    k as usize
}
impl Matrix {
    pub fn from_column(values:&[f64],pos:Pos)->Self {
        if values.len()>256 || values.iter().any(|v|!v.is_finite() || v.abs()>1_000_000.0) {
            fail(pos,"patsy: input outside bounded numeric design matrix subset");
        }
        Self(values.iter().map(|&v|[1.0,v]).collect())
    }
    pub fn len(&self)->i128 { self.0.len() as i128 }
    pub fn shape(&self,axis:i64,pos:Pos)->i128 {
        match axis {0|-2=>self.len(),1|-1=>2,_=>fail(pos,"IndexError: tuple index out of range")}
    }
    pub fn at(&self,row:i64,col:i64,pos:Pos)->f64 {
        let r=index(row,self.0.len(),0,pos);
        let c=index(col,2,1,pos);
        self.0[r][c]
    }
}
