// Strict bounded PNG scanlines for RGB8 (ImageIO) and grayscale8 (PyPNG).
// No external resources, plugins, file access or ancillary metadata.
const MAX_WIRE: usize=1_048_576;
const MAX_DIM: usize=256;
const MAX_CHUNKS: usize=1024;
type Result<T>=std::result::Result<T,&'static str>;

pub(super) struct Image {
    pub(super) width:usize,
    pub(super) height:usize,
    pub(super) pixels:Vec<u8>,
}
fn be32(s:&[u8])->u32 {u32::from_be_bytes(s.try_into().unwrap())}
fn crc32(data:&[u8])->u32 {
    let mut crc=!0u32;
    for &b in data {
        crc^=u32::from(b);
        for _ in 0..8 {crc=if crc&1!=0 {(crc>>1)^0xedb88320}else{crc>>1};}
    }
    !crc
}
fn paeth(a:u8,b:u8,c:u8)->u8 {
    let (a,b,c)=(i16::from(a),i16::from(b),i16::from(c));
    let p=a+b-c;
    let (pa,pb,pc)=((p-a).abs(),(p-b).abs(),(p-c).abs());
    if pa<=pb&&pa<=pc {a as u8}else if pb<=pc{b as u8}else{c as u8}
}
pub(super) fn decode(wire:&[u8],channels:usize)->Result<Image> {
    let color=match channels {1=>0,3=>2,_=>return Err("unsupported PNG channel count")};
    if wire.len()>MAX_WIRE || wire.get(..8)!=Some(b"\x89PNG\r\n\x1a\n") {
        return Err("invalid PNG signature or wire size");
    }
    let (mut width,mut height)=(0usize,0usize);
    let mut at=8;
    let mut chunks=0;
    let mut idat=Vec::new();
    let mut idats=0;
    let mut ended=false;
    while at<wire.len() {
        chunks+=1;
        if chunks>MAX_CHUNKS || wire.len()-at<12 {return Err("truncated PNG chunk or chunk cap");}
        let n=be32(&wire[at..at+4]) as usize;
        if n>wire.len()-at-12 {return Err("truncated PNG chunk data");}
        let kind=&wire[at+4..at+8];
        let body=&wire[at+8..at+8+n];
        let expected=be32(&wire[at+8+n..at+12+n]);
        if crc32(&wire[at+4..at+8+n])!=expected {return Err("PNG chunk CRC mismatch");}
        at+=12+n;
        match kind {
            b"IHDR" if chunks==1 && n==13=>{
                width=be32(&body[..4]) as usize;height=be32(&body[4..8]) as usize;
                if !(1..=MAX_DIM).contains(&width)||!(1..=MAX_DIM).contains(&height)
                    ||body[8..]!=[8,color,0,0,0] {return Err("PNG dimensions or format outside bounded noninterlaced 8-bit subset");}
            }
            b"IDAT" if chunks>1&&width!=0=>{
                idats+=1;
                idat.extend_from_slice(body);
            }
            b"IEND" if idats>0&&n==0&&at==wire.len()=>{
                ended=true;break;
            }
            _=>return Err("PNG requires exactly IHDR, consecutive IDAT, and final empty IEND"),
        }
    }
    if !ended || idat.is_empty(){return Err("PNG requires nonempty IDAT stream and final IEND");}
    // Existing bounded zlib decoder validates header, dictionary prohibition,
    // strict DEFLATE framing, Adler32 and global 4 MiB decompression cap.
    let raw=super::py_zlib::decode(&idat)?;
    let stride=width*channels;
    if raw.len()!=height*(stride+1){return Err("PNG decoded scanline length mismatch");}
    let mut pixels=vec![0u8;width*height*channels];
    for y in 0..height {
        let start=y*(stride+1);
        let filter=raw[start];
        if filter>4{return Err("unsupported PNG scanline filter");}
        for x in 0..stride {
            let at=y*stride+x;
            let a=if x>=channels{pixels[at-channels]}else{0};
            let b=if y>0{pixels[at-stride]}else{0};
            let c=if y>0&&x>=channels{pixels[at-stride-channels]}else{0};
            let pred=match filter {
                0=>0,1=>a,2=>b,3=>((u16::from(a)+u16::from(b))/2) as u8,4=>paeth(a,b,c),
                _=>unreachable!(),
            };
            pixels[at]=raw[start+1+x].wrapping_add(pred);
        }
    }
    Ok(Image{width,height,pixels})
}
