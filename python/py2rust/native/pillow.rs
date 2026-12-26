// Bounded uniform RGB image and integer pixel tuple; no decoding or I/O.
use super::py_rt::{fail, Pos};
use std::fmt;
#[derive(Clone, Copy, Debug)]
pub struct Pixel(pub i128, pub i128, pub i128);
impl Pixel {
    pub fn len(&self) -> i128 { 3 }
    pub fn at(&self,index:i128,pos:Pos)->i128 {
        if index < isize::MIN as i128 || index > isize::MAX as i128 {
            fail(pos,"IndexError: cannot fit 'int' into an index-sized integer");
        }
        match index {0|-3=>self.0,1|-2=>self.1,2|-1=>self.2,_=>fail(pos,"IndexError: tuple index out of range")}
    }
}
impl fmt::Display for Pixel {
    fn fmt(&self,out:&mut fmt::Formatter<'_>)->fmt::Result {write!(out,"({}, {}, {})",self.0,self.1,self.2)}
}
struct UniformRgbImage {width:usize,height:usize,pixel:[u8;3]}
impl UniformRgbImage {
    fn new(w:i128,h:i128,r:i128,g:i128,b:i128,pos:Pos)->Self {
        if !(1..=256).contains(&w)||!(1..=256).contains(&h)||![r,g,b].iter().all(|n|(0..=255).contains(n)) {
            fail(pos,"ValueError: Pillow RGB image outside restricted bounds");
        }
        Self{width:w as usize,height:h as usize,pixel:[r as u8,g as u8,b as u8]}
    }
    fn getpixel(&self,x:i128,y:i128,pos:Pos)->Pixel {
        if x<0 || y<0 || x>=self.width as i128 || y>=self.height as i128 {
            fail(pos,"IndexError: image index out of range");
        }
        let [r,g,b]=self.pixel;
        Pixel(r.into(),g.into(),b.into())
    }
}
pub fn getpixel(w:i128,h:i128,r:i128,g:i128,b:i128,x:i128,y:i128,pos:Pos)->Pixel {
    UniformRgbImage::new(w,h,r,g,b,pos).getpixel(x,y,pos)
}
