// Bounded stateful facade for one explicitly configured QR code.
// Only fixed version/mask/ECL, forced byte mode, and read-only matrix snapshots.
use std::{cell::RefCell,rc::Rc};
use super::py_rt::{fail,Pos};
use super::py_qr_v1::encode;

enum State {Empty,Data(Vec<u8>),Made([[bool;21];21])}
#[derive(Clone)]
pub struct Code(Rc<RefCell<State>>);
#[derive(Clone)]
pub struct Matrix([[bool;21];21]);
#[derive(Clone)]
pub struct Row([bool;21]);

impl Code {
    pub fn new()->Self{Self(Rc::new(RefCell::new(State::Empty)))}
    pub fn add_data(&self,data:&[u8],pos:Pos){
        if data.is_empty()||data.len()>17||!data.is_ascii(){fail(pos,"qrcode requires 1..17 ASCII bytes in byte mode");}
        let mut state=self.0.borrow_mut();
        if !matches!(*state,State::Empty){fail(pos,"qrcode requires exactly one add_data before make");}
        *state=State::Data(data.to_vec());
    }
    pub fn make(&self,pos:Pos){
        let mut state=self.0.borrow_mut();
        let data=match &*state {State::Data(d)=>d,_=>fail(pos,"qrcode make(fit=False) requires one add_data and no previous make")};
        let m=encode(data).unwrap_or_else(|e|fail(pos,e));
        *state=State::Made(m);
    }
    pub fn matrix(&self,pos:Pos)->Matrix{
        match &*self.0.borrow(){State::Made(m)=>Matrix(*m),_=>fail(pos,"qrcode get_matrix requires explicit make(fit=False) first")}
    }
}
fn idx(i:i128,pos:Pos)->usize{
    let i=if i<0{21+i}else{i};
    if !(0..21).contains(&i){fail(pos,"qrcode matrix index out of range");}
    i as usize
}
impl Matrix {
    pub fn len(&self)->i128{21}
    pub fn at(&self,i:i128,pos:Pos)->Row{Row(self.0[idx(i,pos)])}
    pub fn text(&self)->String{
        let rows:Vec<String>=self.0.iter().map(|r|Row(*r).text()).collect();
        format!("[{}]",rows.join(", "))
    }
}
impl Row {
    pub fn len(&self)->i128{21}
    pub fn at(&self,i:i128,pos:Pos)->bool{self.0[idx(i,pos)]}
    pub fn text(&self)->String{
        let pieces:Vec<&str>=self.0.iter().map(|&b|if b{"True"}else{"False"}).collect();
        format!("[{}]",pieces.join(", "))
    }
}
