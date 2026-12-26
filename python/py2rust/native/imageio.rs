// Immediate checked projections of bounded RGB8 PNG through imageio.v3.imread.
use super::py_rt::{fail,Pos};
use super::py_png_decode::{decode,Image};
fn image(wire:&[u8],pos:Pos)->Image {
    decode(wire,3).unwrap_or_else(|e|fail(pos,&format!("imageio.v3.imread: {e}")))
}
fn idx(i:i128,n:usize,pos:Pos)->usize {
    let n=n as i128;
    let i=if i<0{n+i}else{i};
    if i<0||i>=n{fail(pos,"imageio.v3.imread: index outside known dimensions");}
    i as usize
}
pub fn shape(wire:&[u8],axis:i128,pos:Pos)->i128 {
    let im=image(wire,pos);
    [im.height,im.width,3][idx(axis,3,pos)] as i128
}
pub fn dtype(wire:&[u8],pos:Pos)->String {
    let _=image(wire,pos);
    String::from("uint8")
}
pub fn pixel(wire:&[u8],y:i128,x:i128,c:i128,pos:Pos)->i128 {
    let im=image(wire,pos);
    let y=idx(y,im.height,pos);let x=idx(x,im.width,pos);let c=idx(c,3,pos);
    i128::from(im.pixels[(y*im.width+x)*3+c])
}
