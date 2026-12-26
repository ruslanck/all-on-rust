// Canonical one-rectangle SVG rasterizer: exact integer-aligned pixels.
// No general XML/CSS parser, external resources, fonts, or file access.
use super::py_rt::{fail,Pos};

struct Rect {w:usize,h:usize,x:usize,y:usize,rw:usize,rh:usize,color:[u8;3]}
fn eat(s:&mut &[u8],prefix:&[u8])->Option<()> { *s=s.strip_prefix(prefix)?; Some(()) }
fn number(s:&mut &[u8],min:usize,max:usize)->Option<usize>{
    let n=s.iter().take_while(|c|c.is_ascii_digit()).count();
    if n==0||n>3||(n>1&&s[0]==b'0'){return None}
    let mut value=0usize;
    for &c in &s[..n]{value=value*10+usize::from(c-b'0')}
    if !(min..=max).contains(&value){return None}
    *s=&s[n..];Some(value)
}
fn hex(c:u8)->Option<u8>{Some(match c{b'0'..=b'9'=>c-b'0',b'a'..=b'f'=>c-b'a'+10,b'A'..=b'F'=>c-b'A'+10,_=>return None})}
fn parse(mut s:&[u8])->Option<Rect>{
    if s.len()>256 {return None}
    eat(&mut s,b"<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"")?;
    let w=number(&mut s,1,256)?;
    eat(&mut s,b"\" height=\"")?;
    let h=number(&mut s,1,256)?;
    eat(&mut s,b"\"><rect x=\"")?;
    let x=number(&mut s,0,255)?;
    eat(&mut s,b"\" y=\"")?;
    let y=number(&mut s,0,255)?;
    eat(&mut s,b"\" width=\"")?;
    let rw=number(&mut s,1,256)?;
    eat(&mut s,b"\" height=\"")?;
    let rh=number(&mut s,1,256)?;
    eat(&mut s,b"\" fill=\"#")?;
    let digits=s.get(..6)?;
    let color=[hex(digits[0])?*16+hex(digits[1])?,hex(digits[2])?*16+hex(digits[3])?,hex(digits[4])?*16+hex(digits[5])?];
    s=&s[6..];eat(&mut s,b"\"/></svg>")?;
    if !s.is_empty()||x+rw>w||y+rh>h{return None}
    Some(Rect{w,h,x,y,rw,rh,color})
}
fn crc32(data:&[u8])->u32{
    let mut c=!0u32;
    for &b in data{
        c^=u32::from(b);
        for _ in 0..8{c=(c>>1)^(0xedb88320 & (0u32.wrapping_sub(c&1)))}
    }
    !c
}
fn chunk(png:&mut Vec<u8>,kind:&[u8;4],body:&[u8]){
    png.extend_from_slice(&(body.len() as u32).to_be_bytes());
    let start=png.len();png.extend_from_slice(kind);png.extend_from_slice(body);
    let crc=crc32(&png[start..]);png.extend_from_slice(&crc.to_be_bytes());
}
fn encode(rect:Rect,pos:Pos)->Vec<u8>{
    let opaque=rect.x==0&&rect.y==0&&rect.rw==rect.w&&rect.rh==rect.h;
    let channels=if opaque{3}else{4};
    let mut rows=Vec::with_capacity(rect.h*(rect.w*channels+1));
    for y in 0..rect.h{
        rows.push(0); // PNG filter None
        for x in 0..rect.w{
            if x>=rect.x && x<rect.x+rect.rw && y>=rect.y && y<rect.y+rect.rh{
                rows.extend_from_slice(&rect.color);
                if !opaque{rows.push(255)}
            }else{
                rows.extend_from_slice(&[0,0,0,0]);
            }
        }
    }
    let compressed=super::py_zlib::encode(&rows).unwrap_or_else(|e|fail(pos,e));
    let mut png=b"\x89PNG\r\n\x1a\n".to_vec();
    let mut ihdr=Vec::with_capacity(13);
    ihdr.extend_from_slice(&(rect.w as u32).to_be_bytes());
    ihdr.extend_from_slice(&(rect.h as u32).to_be_bytes());
    ihdr.extend_from_slice(&[8,if opaque{2}else{6},0,0,0]);
    chunk(&mut png,b"IHDR",&ihdr);chunk(&mut png,b"IDAT",&compressed);chunk(&mut png,b"IEND",&[]);
    png
}
pub fn render(source:&[u8],pos:Pos)->String{
    let rect=parse(source).unwrap_or_else(||fail(pos,"ValueError: CairoSVG source outside canonical rectangle grammar"));
    String::from_utf8(super::py_base64::encode(&encode(rect,pos))).expect("base64 ASCII")
}
