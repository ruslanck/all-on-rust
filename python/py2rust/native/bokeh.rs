// Independent bounded native ColumnDataSource projections (Bokeh 3.10.2).
use super::py_rt::{fail, IntList, Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Names(Rc<[String]>);
impl Names {
    pub fn len(&self)->i128 { self.0.len() as i128 }
    pub fn at(&self,n:i128,pos:Pos)->String {
        if isize::try_from(n).is_err(){fail(pos,"IndexError: cannot fit 'int' into an index-sized integer")}
        let i=if n<0{self.len()+n}else{n};
        if !(0..self.len()).contains(&i){fail(pos,"IndexError: list index out of range")}
        self.0[i as usize].clone()
    }
    pub fn text(&self)->String {
        let mut out=String::from("[");
        for (i,s) in self.0.iter().enumerate(){
            if i!=0{out.push_str(", ")}
            let quote=if s.contains('\'')&&!s.contains('"'){'"'}else{'\''};
            out.push(quote);
            for c in s.chars(){
                if c==quote||c=='\\'{out.push('\\')}
                out.push(c);
            }
            out.push(quote);
        }
        out.push(']');out
    }
}
fn validate(columns:&[(&str,&[i128])],pos:Pos){
    if columns.len()>64{fail(pos,"bokeh: column count outside bounded subset")}
    let rows=columns.first().map_or(0,|(_,v)|v.len());
    if rows.saturating_mul(columns.len())>4096{fail(pos,"bokeh: cell count outside bounded subset")}
    for (i,(name,values)) in columns.iter().enumerate(){
        if name.len()>128||name.bytes().any(|b|!(32..=126).contains(&b))||values.len()!=rows
           ||columns[..i].iter().any(|(other,_)|other==name){
            fail(pos,"bokeh: invalid, duplicate, or unequal column outside bounded subset")
        }
    }
}
pub fn names(columns:&[(&str,&[i128])],pos:Pos)->Names{
    validate(columns,pos);Names(columns.iter().map(|(n,_)|n.to_string()).collect::<Vec<_>>().into())
}
pub fn column(columns:&[(&str,&[i128])],key:&str,pos:Pos)->IntList{
    validate(columns,pos);
    IntList::new(columns.iter().find(|(n,_)|*n==key).unwrap_or_else(||fail(pos,"bokeh: missing column outside bounded subset")).1.to_vec())
}
