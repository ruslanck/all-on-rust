// Classic uncompressed grayscale8 TIFF, exact minimal one-strip layout.
// No arbitrary IFD walks, codecs, plugins, metadata, resources or I/O.
use super::py_rt::{fail,Pos};

const PIXELS:usize=134;
struct Image<'a>{width:usize,height:usize,pixels:&'a [u8]}
fn parse(wire:&[u8])->Option<Image<'_>> {
    if wire.len()<PIXELS+1 || wire.len()>PIXELS+256*256 {return None}
    let little=match &wire[..2] {b"II"=>true,b"MM"=>false,_=>return None};
    let u16at=|n:usize| {
        let a=[wire[n],wire[n+1]];
        if little {u16::from_le_bytes(a)} else {u16::from_be_bytes(a)}
    };
    let u32at=|n:usize| {
        let a=[wire[n],wire[n+1],wire[n+2],wire[n+3]];
        if little {u32::from_le_bytes(a)} else {u32::from_be_bytes(a)}
    };
    if u16at(2)!=42 || u32at(4)!=8 || u16at(8)!=10 || u32at(130)!=0 {return None}
    let mut values=[0u32;10];
    for (i,(tag,kind)) in [(256,4),(257,4),(258,3),(259,3),(262,3),(273,4),(277,3),(278,4),(279,4),(284,3)].into_iter().enumerate() {
        let n=10+12*i;
        if u16at(n)!=tag || u16at(n+2)!=kind || u32at(n+4)!=1 {return None}
        values[i]=if kind==3 {
            if u16at(n+10)!=0 {return None}
            u32::from(u16at(n+8))
        }else{u32at(n+8)};
    }
    let [w,h,bits,compression,photo,strip,samples,rows,count,planar]=values;
    if !(1..=256).contains(&w)||!(1..=256).contains(&h)||bits!=8||compression!=1||photo!=1
        ||strip!=PIXELS as u32||samples!=1||rows!=h||count!=w*h||planar!=1
        ||wire.len()!=PIXELS+(w*h) as usize {return None}
    Some(Image{width:w as usize,height:h as usize,pixels:&wire[PIXELS..]})
}
fn checked(wire:&[u8],pos:Pos)->Image<'_>{parse(wire).unwrap_or_else(||fail(pos,"ValueError: tifffile wire outside restricted canonical grayscale TIFF grammar"))}
fn index(n:i128,size:usize,pos:Pos)->usize{
    let size=size as i128;
    let i=if n<0{n.checked_add(size).unwrap_or(i128::MIN)}else{n};
    if !(0..size).contains(&i){fail(pos,"IndexError: tifffile index out of restricted bounds")}
    i as usize
}
pub fn shape(wire:&[u8],axis:i128,pos:Pos)->i128{
    let im=checked(wire,pos);
    [im.height,im.width][index(axis,2,pos)] as i128
}
pub fn dtype(wire:&[u8],pos:Pos)->String{
    let _=checked(wire,pos);
    "uint8".to_owned()
}
pub fn pixel(wire:&[u8],row:i128,col:i128,pos:Pos)->i128{
    let im=checked(wire,pos);
    let y=index(row,im.height,pos);let x=index(col,im.width,pos);
    i128::from(im.pixels[y*im.width+x])
}
