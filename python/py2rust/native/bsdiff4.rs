// BSDIFF40 subset: one positional overlap delta + extra tail. Independent
// bounded BZip2 encoder (RLE1/BWT/MTF/RLE2, two fixed canonical code tables).
use super::py_bytes::Bytes;
use super::py_rt::{fail,Pos};
type Result<T> = std::result::Result<T,&'static str>;
const CAP:usize=256;
const ERR:&str="ValueError: bsdiff4 outside bounded canonical BSDIFF40 subset";
struct Bits { wire:Vec<u8>, used:u8 }
impl Bits {
    fn new()->Self { Self{wire:b"BZh1".to_vec(),used:0} }
    fn put(&mut self,n:usize,value:u64) {
        for k in (0..n).rev() {
            if self.used==0 {self.wire.push(0);}
            let end=self.wire.len()-1;
            self.wire[end]|=(((value>>k)&1) as u8)<<(7-self.used);
            self.used=(self.used+1)%8;
        }
    }
}
fn crc(data:&[u8])->u32 {
    let mut c=!0u32;
    for &b in data {
        c^=u32::from(b)<<24;
        for _ in 0..8 {c=if c&0x80000000!=0 {(c<<1)^0x04c11db7}else{c<<1};}
    }
    !c
}
fn zeros(mut run:usize, out:&mut Vec<usize>) {
    while run>0 {let digit=(run-1)%2;out.push(digit);run=(run-1)/2;}
}
fn compress(data:&[u8])->Vec<u8> {
    let mut bits=Bits::new();
    let mut checksum=0;
    if !data.is_empty(){
        checksum=crc(data);
        let mut rle=Vec::new();
        let mut i=0;
        while i<data.len() {
            let b=data[i];
            let mut j=i+1;
            while j<data.len()&&data[j]==b&&j-i<259 {j+=1;}
            let n=j-i;
            rle.extend(std::iter::repeat_n(b,n.min(4)));
            if n>=4{rle.push((n-4) as u8);}
            i=j;
        }
        let mut rotations:Vec<usize>=(0..rle.len()).collect();
        rotations.sort_by(|&a,&b| (0..rle.len()).map(|i|rle[(a+i)%rle.len()]).cmp((0..rle.len()).map(|i|rle[(b+i)%rle.len()])));
        let origin=rotations.iter().position(|&i|i==0).unwrap();
        let bwt:Vec<u8>=rotations.iter().map(|&i|rle[(i+rle.len()-1)%rle.len()]).collect();
        let mut alphabet=bwt.clone();alphabet.sort_unstable();alphabet.dedup();
        let mut mtf=alphabet.clone();
        let mut symbols=Vec::new();let mut run=0usize;
        for b in bwt {
            let i=mtf.iter().position(|&c|c==b).unwrap();
            if i==0 {run+=1;} else {
                zeros(run,&mut symbols);run=0;
                symbols.push(i+1);mtf.remove(i);mtf.insert(0,b);
            }
        }
        zeros(run,&mut symbols);
        symbols.push(alphabet.len()+1);
        bits.put(48,0x314159265359);bits.put(32,u64::from(checksum));bits.put(1,0);bits.put(24,origin as u64);
        let mut flags=0u64;let mut masks=[0u64;16];
        for b in alphabet.iter().copied(){let g=usize::from(b/16);flags|=1<<(15-g);masks[g]|=1<<(15-b%16);}
        bits.put(16,flags);
        for mask in masks {if mask!=0 {bits.put(16,mask);}}
        let alpha=alphabet.len()+2;
        let width=(usize::BITS-(alpha-1).leading_zeros()) as usize;
        bits.put(3,2);let selectors=symbols.len().div_ceil(50);bits.put(15,selectors as u64);
        for _ in 0..selectors {bits.put(1,0);}
        for _ in 0..2 {bits.put(5,width as u64);for _ in 0..alpha {bits.put(1,0);}}
        for s in symbols {bits.put(width,s as u64);}
    }
    bits.put(48,0x177245385090);bits.put(32,u64::from(checksum));bits.wire
}
fn number(out:&mut Vec<u8>,n:usize){out.extend((n as u64).to_le_bytes());}
fn read_number(s:&[u8])->Result<usize>{
    let n=u64::from_le_bytes(s.try_into().map_err(|_|ERR)?);
    if n>>63!=0 {return Err(ERR);}usize::try_from(n).map_err(|_|ERR)
}
pub(super) fn build(old:&[u8],new:&[u8])->Result<Vec<u8>> {
    if old.len()>CAP || new.len()>CAP{return Err(ERR);}
    let n=old.len().min(new.len());
    let mut control=Vec::new();number(&mut control,n);number(&mut control,new.len()-n);number(&mut control,0);
    let delta:Vec<u8>=new[..n].iter().zip(&old[..n]).map(|(&a,&b)|a.wrapping_sub(b)).collect();
    let c=compress(&control);let d=compress(&delta);let e=compress(&new[n..]);
    let mut wire=b"BSDIFF40".to_vec();number(&mut wire,c.len());number(&mut wire,d.len());number(&mut wire,new.len());
    wire.extend(c);wire.extend(d);wire.extend(e);Ok(wire)
}
pub(super) fn apply(old:&[u8],wire:&[u8])->Result<Vec<u8>>{
    if old.len()>CAP||wire.len()<32||wire.len()>2048||!wire.starts_with(b"BSDIFF40"){return Err(ERR);}
    let c=read_number(&wire[8..16])?;let d=read_number(&wire[16..24])?;let new=read_number(&wire[24..32])?;
    if c>1024||d>1024||new>CAP||32+c+d>wire.len(){return Err(ERR);}
    let parts=[&wire[32..32+c],&wire[32+c..32+c+d],&wire[32+c+d..]];
    let mut decoded=Vec::new();
    for (i,p) in parts.iter().enumerate(){
        if p.len()>1024||!p.starts_with(b"BZh1"){return Err(ERR);}
        let data=super::py_bz2::decode(p).map_err(|_|ERR)?;
        if data.len()>if i==0{24}else{CAP}||compress(&data)!=*p{return Err(ERR);}
        decoded.push(data);
    }
    let ctl=&decoded[0];if ctl.len()!=24{return Err(ERR);}
    let n=read_number(&ctl[..8])?;let e=read_number(&ctl[8..16])?;let seek=read_number(&ctl[16..])?;
    if n!=old.len().min(new)||e!=new-n||seek!=0||decoded[1].len()!=n||decoded[2].len()!=e{return Err(ERR);}
    let mut out:Vec<u8>=old[..n].iter().zip(&decoded[1]).map(|(&a,&d)|a.wrapping_add(d)).collect();
    out.extend(&decoded[2]);Ok(out)
}
pub fn roundtrip(old:Bytes,new:Bytes,pos:Pos)->Bytes{
    let wire=build(old.as_slice(),new.as_slice()).unwrap_or_else(|e|fail(pos,e));
    Bytes::from_vec(apply(old.as_slice(),&wire).unwrap_or_else(|e|fail(pos,e)))
}
