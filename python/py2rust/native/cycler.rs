// Independent finite single-property cycler 0.12.1 literal-string subset.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
fn bounded(s:&str)->bool{s.len()<=128 && s.bytes().all(|b|(32..=126).contains(&b))}
fn repr(s:&str)->String{
    let q=if s.contains('\'')&&!s.contains('"'){'"'}else{'\''};
    let mut out=String::new();out.push(q);
    for c in s.chars(){
        if c==q||c=='\\'{out.push('\\')}
        out.push(c);
    }
    out.push(q);out
}
#[derive(Clone)]
pub struct Cycle{label:Rc<str>, values:Rc<[String]>}
#[derive(Clone)]
pub struct Row{label:Rc<str>, value:String}
impl Cycle{
    pub fn new(label:&str,values:&[&str],pos:Pos)->Self{
        if !bounded(label)||values.len()>4096||values.iter().any(|v|!bounded(v)){
            fail(pos,"cycler: literal key/value outside bounded subset")
        }
        Self{label:Rc::from(label),values:values.iter().map(|v|v.to_string()).collect::<Vec<_>>().into()}
    }
    pub fn len(&self)->i128{self.values.len() as i128}
    pub fn cells(self)->impl Iterator<Item=Row>{
        (0..self.values.len()).map(move |i|Row{label:self.label.clone(),value:self.values[i].clone()})
    }
    pub fn text(&self)->String{
        let mut out=format!("cycler({}, [",repr(&self.label));
        for (i,v) in self.values.iter().enumerate(){if i>0{out.push_str(", ")}out.push_str(&repr(v))}
        out.push_str("])");out
    }
}
impl Row{
    pub fn len(&self)->i128{1}
    pub fn at(&self,label:&str,pos:Pos)->String{
        if &*self.label!=label {fail(pos,&format!("KeyError: {}",repr(label)))}
        self.value.clone()
    }
    pub fn text(&self)->String{format!("{{{}: {}}}",repr(&self.label),repr(&self.value))}
}
