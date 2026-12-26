// One bounded rectangle in a shared Drawing; exact drawsvg 2.5.1 text.
// No general DOM, resource loading, files, styles, or markup inputs.
use super::py_rt::{fail,Pos};
use std::cell::RefCell;
use std::rc::Rc;
struct Rect{x:i128,y:i128,w:i128,h:i128,fill:String}
struct State{w:i128,h:i128,rect:Option<Rect>}
#[derive(Clone)]
pub struct Drawing(Rc<RefCell<State>>);
impl Drawing{
    pub fn new(w:i128,h:i128,pos:Pos)->Self{
        if !(1..=256).contains(&w)||!(1..=256).contains(&h){
            fail(pos,"ValueError: drawsvg drawing dimensions outside restricted bounds")
        }
        Self(Rc::new(RefCell::new(State{w,h,rect:None})))
    }
    pub fn append(&self,x:i128,y:i128,w:i128,h:i128,fill:&str,pos:Pos){
        let mut s=self.0.borrow_mut();
        if s.rect.is_some(){fail(pos,"ValueError: drawsvg permits exactly one rectangle per drawing")}
        if !(0..=255).contains(&x)||!(0..=255).contains(&y)||!(1..=256).contains(&w)||!(1..=256).contains(&h)||x+w>s.w||y+h>s.h{
            fail(pos,"ValueError: drawsvg rectangle outside restricted drawing bounds")
        }
        let b=fill.as_bytes();
        if b.len()!=7||b[0]!=b'#'||!b[1..].iter().all(u8::is_ascii_hexdigit){
            fail(pos,"ValueError: drawsvg fill must be literal six-digit hex color")
        }
        s.rect=Some(Rect{x,y,w,h,fill:fill.to_owned()});
    }
    pub fn as_svg(&self,pos:Pos)->String{
        let s=self.0.borrow();
        let r=s.rect.as_ref().unwrap_or_else(||fail(pos,"ValueError: drawsvg requires one rectangle before as_svg"));
        format!("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<svg xmlns=\"http://www.w3.org/2000/svg\" xmlns:xlink=\"http://www.w3.org/1999/xlink\"\n     width=\"{}\" height=\"{}\" viewBox=\"0 0 {} {}\">\n<defs>\n</defs>\n<rect x=\"{}\" y=\"{}\" width=\"{}\" height=\"{}\" fill=\"{}\" />\n</svg>",
                  s.w,s.h,s.w,s.h,r.x,r.y,r.w,r.h,r.fill)
    }
}
