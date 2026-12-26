// Strict bounded synthetic vCard 3.0 with empty N and one FN.
// No contact store, URI fields, encoded resources, files, or general vCard parser.
use super::py_rt::{fail,Pos};
fn invalid(pos:Pos)->!{fail(pos,"ValueError: vobject outside bounded synthetic vCard FN grammar")}
fn ordinary(c:char)->bool{
 matches!(c,'\t'|'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}')
}
fn parse(wire:&str,pos:Pos)->String{
 if wire.len()>2048||!wire.ends_with('\n'){invalid(pos)}
 let eol=if wire.contains('\r'){"\r\n"}else{"\n"};
 let mut lines=wire.strip_suffix(eol).unwrap_or_else(||invalid(pos)).split(eol);
 if lines.next()!=Some("BEGIN:VCARD")||lines.next()!=Some("VERSION:3.0")||lines.next()!=Some("N:;;;;"){invalid(pos)}
 let mut raw=lines.next().and_then(|s|s.strip_prefix("FN:")).unwrap_or_else(||invalid(pos)).to_owned();
 let mut folds=0;
 loop{
  let l=lines.next().unwrap_or_else(||invalid(pos));
  if l=="END:VCARD"{break}
  if folds==16||l.len()<2||!matches!(l.as_bytes()[0],b' '|b'\t'){invalid(pos)}
  folds+=1;raw.push_str(&l[1..]);
 }
 if lines.next().is_some(){invalid(pos)}
 // The pinned reference's legacy quoted-printable preprocessor searches
 // the UNFOLDED logical line for this marker even without a parameter.
 if raw.to_ascii_lowercase().contains("quoted-printable"){invalid(pos)}
 let mut out=String::new();let mut chars=raw.chars();let mut count=0usize;
 while let Some(c)=chars.next(){
  count+=1;if count>256||!ordinary(c){invalid(pos)}
  match c{
   '\\'=>match chars.next(){Some('n'|'N')=>out.push('\n'),Some(x@('\\'|','|';'))=>out.push(x),_=>invalid(pos)},
   ','|';'|':'|'/'|'@'=>invalid(pos),
   _=>out.push(c),
  }
 }
 out
}
pub fn fn_value(wire:&str,pos:Pos)->String{parse(wire,pos)}
pub fn name(wire:&str,pos:Pos)->String{let _=parse(wire,pos);String::from("VCARD")}
pub fn fn_name(wire:&str,pos:Pos)->String{let _=parse(wire,pos);String::from("FN")}
