// Canonical CFB v3/BIFF8 workbook with exactly one numeric A1 in Sheet1.
// Independently serialized fields and FAT chain, not a copied reference file.
// No formulas, external links, macros, arbitrary streams or filesystem I/O.
use super::py_rt::{fail,Pos};
const FREE:u32=0xffff_ffff;
const END:u32=0xffff_fffe;
const FAT:u32=0xffff_fffd;
fn u16le(out:&mut Vec<u8>,n:u16){out.extend_from_slice(&n.to_le_bytes());}
fn u32le(out:&mut Vec<u8>,n:u32){out.extend_from_slice(&n.to_le_bytes());}
fn write16(out:&mut [u8],off:usize,n:u16){out[off..off+2].copy_from_slice(&n.to_le_bytes());}
fn write32(out:&mut [u8],off:usize,n:u32){out[off..off+4].copy_from_slice(&n.to_le_bytes());}
fn words(v:&[u16])->Vec<u8>{let mut out=Vec::new();for &n in v{u16le(&mut out,n);}out}
fn rec(out:&mut Vec<u8>,id:u16,payload:&[u8]){
 u16le(out,id);u16le(out,payload.len() as u16);out.extend_from_slice(payload);
}
fn word(out:&mut Vec<u8>,id:u16,value:u16){rec(out,id,&value.to_le_bytes());}
fn bof(out:&mut Vec<u8>,kind:u16){
 let mut payload=words(&[0x0600,kind,0x0dbb,1997]);u32le(&mut payload,0x41);u32le(&mut payload,6);
 rec(out,0x0809,&payload);
}
fn xf(style:bool)->Vec<u8>{
 let mut payload=words(&[0,0,if style{0xfff5}else{1}]); // Arial, General, locked; parent style 0/0xfff
 payload.extend_from_slice(&[0x20,0,0,0]);u32le(&mut payload,0);u32le(&mut payload,0);
 u16le(&mut payload,0x20c0);payload
}
fn biff(value:i128)->Vec<u8>{
 let mut out=Vec::with_capacity(4096);
 bof(&mut out,5);word(&mut out,0xe1,1200);word(&mut out,0xc1,0);rec(&mut out,0xe2,&[]);
 let mut access=vec![b' ';112];access[..3].fill(0);rec(&mut out,0x5c,&access);
 for (id,v) in [(0x42,1200),(0x161,0),(0x13d,1),(0x19,0),(0x12,0),(0x13,0),(0x1af,0),(0x1bc,0)] {word(&mut out,id,v);}
 rec(&mut out,0x3d,&words(&[0,0,16000,9000,0x38,0,0,1,600]));
 for (id,v) in [(0x40,0),(0x8d,0),(0x22,0),(0x0e,1),(0x1b7,0),(0xda,0)] {word(&mut out,id,v);}
 let mut font=words(&[200,0,0x7fff,400,0]);font.extend_from_slice(&[0,0,0,0,5,0]);font.extend_from_slice(b"Arial");
 rec(&mut out,0x31,&font);
 for i in 0..16{rec(&mut out,0xe0,&xf(i<15));}
 let mut style=words(&[0x8000]);style.extend_from_slice(&[0,0xff]);rec(&mut out,0x293,&style);
 word(&mut out,0x160,0);
 // BOUNDSHEET8's absolute byte offset points to worksheet BOF after global EOF.
 let mut bounds=Vec::new();u32le(&mut bounds,(out.len()+4+14+4) as u32);
 bounds.extend_from_slice(&[0,0,6,0]);bounds.extend_from_slice(b"Sheet1");
 rec(&mut out,0x85,&bounds);rec(&mut out,0x0a,&[]);
 bof(&mut out,0x10);
 for (id,v) in [(0xd,1),(0xc,100),(0xf,1),(0x11,0)]{word(&mut out,id,v);}
 rec(&mut out,0x10,&0.001f64.to_le_bytes());word(&mut out,0x5f,1);
 rec(&mut out,0x80,&words(&[0,0,0,0]));rec(&mut out,0x225,&words(&[0,300]));word(&mut out,0x81,0);
 let mut dim=Vec::new();u32le(&mut dim,0);u32le(&mut dim,1);dim.extend_from_slice(&words(&[0,1,0]));rec(&mut out,0x200,&dim);
 let mut row=words(&[0,0,1,300,0,0]);u32le(&mut row,0x100);rec(&mut out,0x208,&row);
 let mut number=words(&[0,0,15]);number.extend_from_slice(&(value as f64).to_le_bytes());rec(&mut out,0x203,&number);
 let mut window=words(&[0x6b6,0,0]);u32le(&mut window,0x40);window.extend_from_slice(&words(&[0,100]));u32le(&mut window,0);
 rec(&mut out,0x23e,&window);rec(&mut out,0x0a,&[]);
 debug_assert_eq!(out.len(),0x369);
 out.resize(4096,0);out
}
fn directory(name:&str,kind:u8,child:u32,start:u32,size:u64)->[u8;128]{
 let mut entry=[0u8;128];let mut len=0;
 for unit in name.encode_utf16().chain(std::iter::once(0)){write16(&mut entry,len,unit);len+=2;}
 write16(&mut entry,64,len as u16);entry[66]=kind;entry[67]=1; // black
 write32(&mut entry,68,FREE);write32(&mut entry,72,FREE);write32(&mut entry,76,child);
 write32(&mut entry,116,start);entry[120..128].copy_from_slice(&size.to_le_bytes());entry
}
fn cfb(value:i128)->Vec<u8>{
 let mut header=[0u8;512];
 header[..8].copy_from_slice(&[0xd0,0xcf,0x11,0xe0,0xa1,0xb1,0x1a,0xe1]);
 for (i,n) in [0x3e,3,0xfffe,9,6].into_iter().enumerate(){write16(&mut header,24+2*i,n);}
 // Exact v3 layout: directory SID0, Workbook SIDs1..8, FAT SID9, no MiniFAT/DIFAT sectors.
 for (i,n) in [0,1,0,0,4096,END,0,END,0].into_iter().enumerate(){write32(&mut header,40+4*i,n);}
 for i in 0..109{write32(&mut header,76+4*i,if i==0{9}else{FREE});}
 let mut out=header.to_vec();
 out.extend_from_slice(&directory("Root Entry",5,1,END,0));
 out.extend_from_slice(&directory("Workbook",2,FREE,1,4096));out.extend_from_slice(&[0;256]);
 out.extend_from_slice(&biff(value));
 for i in 0..128{u32le(&mut out,match i{0|8=>END,1..=7=>i+1,9=>FAT,_=>FREE});}
 debug_assert_eq!(out.len(),5632);out
}
pub fn render(value:i128,pos:Pos)->String{
 if !(-999_999_999_999_999..=999_999_999_999_999).contains(&value){
  fail(pos,"ValueError: xlwt integer outside fifteen-digit numeric cell grammar");
 }
 String::from_utf8(super::py_base64::encode(&cfb(value))).expect("base64 ASCII")
}
