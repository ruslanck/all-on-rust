// Minimal synthetic TrueType SFNT (empty outlines), format-12 cmap and
// custom post-format-2 names only. No font execution, rendering or I/O.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
type Result<T> = std::result::Result<T, &'static str>;
const MAX_WIRE: usize=16_384;
const TAGS: [&[u8;4];6]=[b"cmap",b"glyf",b"head",b"loca",b"maxp",b"post"];
const HEADER: [u8;12]=[0,1,0,0,0,6,0,64,0,2,0,32];
const HEAD_PREFIX: [u8;8]=[0,1,0,0,0,1,0,0];
// Fixed generated scaffold after the 4-byte checksumAdjustment.
const HEAD_SUFFIX: [u8;42]=[
    0x5f,0x0f,0x3c,0xf5,0,0,3,0xe8,
    0,0,0,0,0xd0,0,0,0,0,0,0,0,0xd0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,8,0,2,0,0,0,0,
];
fn u16be(b:&[u8])->u16 {u16::from_be_bytes(b.try_into().unwrap())}
fn u32be(b:&[u8])->u32 {u32::from_be_bytes(b.try_into().unwrap())}
fn checksum(b:&[u8], head:bool)->u32 {
    b.chunks(4).enumerate().fold(0u32,|sum,(i,c)| {
        if head&&i==2 {return sum;}
        let mut word=[0u8;4];word[..c.len()].copy_from_slice(c);
        sum.wrapping_add(u32::from_be_bytes(word))
    })
}
pub fn parse(wire:&[u8])->Result<Vec<(u32,String)>> {
    if wire.len()<108 || wire.len()>MAX_WIRE || wire.len()%4!=0 || wire[..12]!=HEADER {
        return Err("unsupported SFNT header or wire size");
    }
    let mut tables:[&[u8];6]=[&[];6];
    let mut at=108usize;
    for (i,tag) in TAGS.iter().enumerate() {
        let rec=&wire[12+i*16..28+i*16];
        if &rec[..4]!=*tag {return Err("expected exactly six canonical sorted SFNT tables");}
        let expect=u32be(&rec[4..8]);
        let offset=u32be(&rec[8..12]) as usize;
        let size=u32be(&rec[12..16]) as usize;
        if offset!=at || at>wire.len() || size>wire.len()-at {
            return Err("invalid or noncontiguous SFNT table extent");
        }
        let end=at+size;
        let padded=end.checked_add(3).ok_or("SFNT offset overflow")? & !3;
        if padded>wire.len() || wire[end..padded].iter().any(|&v|v!=0) {
            return Err("nonzero or truncated SFNT padding");
        }
        let data=&wire[at..end];
        if checksum(data,i==2)!=expect {return Err("SFNT table checksum mismatch");}
        tables[i]=data;
        at=padded;
    }
    if at!=wire.len() || checksum(wire,false)!=0xb1b0afba {return Err("SFNT trailing bytes or global checksum mismatch");}
    let [cmap,glyf,head,loca,maxp,post]=tables;
    if !glyf.is_empty() || head.len()!=54 || head[..8]!=HEAD_PREFIX || head[12..]!=HEAD_SUFFIX {
        return Err("unsupported head or nonempty glyf outline table");
    }
    if maxp.len()!=32 || maxp[..4]!=[0,1,0,0] || maxp[6..].iter().any(|&v|v!=0) {
        return Err("unsupported maxp or nonzero outline/instruction limits");
    }
    let count=u16be(&maxp[4..6]) as usize;
    if !(1..=64).contains(&count) || loca.len()!=2*(count+1) || loca.iter().any(|&v|v!=0) {
        return Err("invalid short empty-outline loca or glyph count");
    }
    let names_at=34+count*2;
    if post.len()<names_at || post[..4]!=[0,2,0,0] || post[4..32].iter().any(|&v|v!=0)
        || u16be(&post[32..34]) as usize!=count || post[34..36]!=[0,0] {
        return Err("unsupported post table or .notdef glyph index");
    }
    for i in 1..count {
        if u16be(&post[34+2*i..36+2*i]) as usize!=257+i {
            return Err("custom post glyph indices must be consecutive");
        }
    }
    let mut names=vec![String::from(".notdef")];
    let mut cursor=names_at;
    for _ in 1..count {
        let size=usize::from(*post.get(cursor).ok_or("truncated custom glyph name length")?);
        cursor+=1;
        if !(1..=32).contains(&size) || size>post.len()-cursor {
            return Err("invalid custom glyph name length");
        }
        let name=&post[cursor..cursor+size];cursor+=size;
        if !name[0].is_ascii_alphabetic() || !name.iter().all(|b|b.is_ascii_alphanumeric()||*b==b'_') {
            return Err("custom glyph names require safe ASCII identifiers");
        }
        let name=std::str::from_utf8(name).unwrap();
        if names.iter().any(|s|s==name) {return Err("duplicate custom glyph name");}
        names.push(name.to_owned());
    }
    if cursor!=post.len() {return Err("trailing post name data");}
    // One Microsoft Unicode full-repertoire format-12 encoding record.
    if cmap.len()<28 || cmap[..16]!=[0,0,0,1,0,3,0,10,0,0,0,12,0,12,0,0]
        || u32be(&cmap[16..20]) as usize!=cmap.len()-12 || cmap[20..24]!=[0,0,0,0] {
        return Err("unsupported cmap or encoding subtable");
    }
    let groups=u32be(&cmap[24..28]) as usize;
    if groups>64 || cmap.len()!=28+12*groups {return Err("invalid bounded cmap group count");}
    let mut out=Vec::with_capacity(groups);
    let mut prev=None;
    for g in cmap[28..].chunks_exact(12) {
        let cp=u32be(&g[..4]);let end=u32be(&g[4..8]);let gid=u32be(&g[8..12]) as usize;
        if cp!=end || char::from_u32(cp).is_none() || prev.is_some_and(|p|p>=cp)
            || gid==0 || gid>=count {
            return Err("cmap requires sorted singleton scalar groups mapped to nonzero valid glyph IDs");
        }
        prev=Some(cp);
        out.push((cp,names[gid].clone()));
    }
    Ok(out)
}
fn checked(wire:&Bytes,pos:Pos)->Vec<(u32,String)> {
    parse(wire.as_slice()).unwrap_or_else(|message|fail(pos,&format!("FontTools subset SFNT error: {message}")))
}
pub fn lookup(wire:Bytes,key:u32,pos:Pos)->String {
    checked(&wire,pos).into_iter().find(|(cp,_)|*cp==key).map(|(_,name)|name)
        .unwrap_or_else(||fail(pos,&format!("KeyError: {key}")))
}
pub fn len(wire:Bytes,pos:Pos)->i128 {checked(&wire,pos).len() as i128}
