// Strict bounded ASCII RTF text subset. No general RTF engine, destinations,
// codepages, binary payloads, resource retrieval, links, fields or objects.
use super::py_rt::{fail,Pos};
const HEADER:&[u8]=b"{\\rtf1\\ansi ";
fn parse(source:&str)->Option<String>{
 let data=source.as_bytes();
 if data.len()>4096 || !data.iter().all(|b|(32..=126).contains(b)) || !data.starts_with(HEADER){return None}
 // Pinned reference preprocesses raw picture/binary, font table and field
 // signatures before tokenization. Exclude these substrings even if escaped.
 for marker in [b"\\pict".as_slice(),b"\\bin",b"\\fonttbl",b"\\field"] {
  if data.windows(marker.len()).any(|part|part.eq_ignore_ascii_case(marker)){return None}
 }
 let mut i=HEADER.len();let mut depth=1usize;let mut out=String::with_capacity(data.len());
 while i<data.len(){
  match data[i]{
   b'{'=>{depth+=1;if depth>16{return None} i+=1;}
   b'}'=>{depth-=1;i+=1;if depth==0{return if i==data.len(){Some(out)}else{None}}}
   b'\\'=>{
    i+=1;if i==data.len(){return None}
    let first=data[i];
    if matches!(first,b'\\'|b'{'|b'}'){out.push(char::from(first));i+=1;continue}
    if !first.is_ascii_alphabetic(){return None}
    let start=i;
    while i<data.len()&&data[i].is_ascii_alphabetic(){i+=1}
    // Signed numeric parameters are not admitted; a lone '-' is ordinary punctuation.
    if data.get(i)==Some(&b'-') && data.get(i+1).is_some_and(u8::is_ascii_digit){return None}
    while i<data.len()&&data[i].is_ascii_digit(){i+=1}
    match &data[start..i]{
      b"par"|b"line"=>out.push('\n'),
      b"tab"=>out.push('\t'),
      b"b"|b"b0"|b"b1"|b"i"|b"i0"|b"i1"|b"ul"|b"ulnone"|b"plain"=>(),
      _=>return None,
    }
    if data.get(i)==Some(&b' '){i+=1}
   }
   c=>{out.push(char::from(c));i+=1;}
  }
 }
 None
}
pub fn rtf_to_text(source:&str,pos:Pos)->String{
 parse(source).unwrap_or_else(||fail(pos,"ValueError: striprtf source outside bounded ASCII RTF grammar"))
}
