// Bounded native EAN-13 full-code checksum. No image, writer, or file access.
use super::py_rt::{fail,Pos};
pub fn ean13(digits:&str,pos:Pos)->String{
    let b=digits.as_bytes();
    if !matches!(b.len(),12|13)||!b.iter().all(u8::is_ascii_digit){
        fail(pos,"barcode ean13 requires exactly 12 or 13 ASCII digits");
    }
    let sum:u32=b[..12].iter().enumerate().map(|(i,&d)|
        u32::from(d-b'0')*if i%2==0{1}else{3}).sum();
    let check=((10-sum%10)%10) as u8+b'0';
    let mut out=String::with_capacity(13);
    out.push_str(&digits[..12]);
    out.push(char::from(check));
    out
}
