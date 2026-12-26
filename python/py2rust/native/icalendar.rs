// Independent bounded content-line parser for one VCALENDAR/VEVENT/SUMMARY.
// No clock, timezone, external resource, file, URI or general iCalendar parser.
use super::py_rt::{fail,Pos};
fn invalid(pos:Pos)->!{fail(pos,"ValueError: icalendar outside bounded one-event SUMMARY grammar")}
fn ordinary(c:char)->bool{matches!(c,'\t'|'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}')}
pub fn summary(wire:&str,pos:Pos)->String{
 if wire.len()>2048||!wire.ends_with('\n'){invalid(pos)}
 let crlf=wire.contains('\r');
 let eol=if crlf{"\r\n"}else{"\n"};
 let mut lines=wire.strip_suffix(eol).unwrap_or_else(||invalid(pos)).split(eol);
 if lines.next()!=Some("BEGIN:VCALENDAR")||lines.next()!=Some("VERSION:2.0"){invalid(pos)}
 let prod=lines.next().and_then(|s|s.strip_prefix("PRODID:")).unwrap_or_else(||invalid(pos));
 if prod.is_empty()||prod.len()>128||prod.starts_with(' ')||prod.ends_with(' ')||!prod.bytes().all(|c|c.is_ascii_alphanumeric()||matches!(c,b' '|b'.'|b'_'|b'/'|b'-')){invalid(pos)}
 if lines.next()!=Some("BEGIN:VEVENT"){invalid(pos)}
 let mut text=lines.next().and_then(|s|s.strip_prefix("SUMMARY:")).unwrap_or_else(||invalid(pos)).to_owned();
 let mut folds=0;
 loop{
  let l=lines.next().unwrap_or_else(||invalid(pos));
  if l=="END:VEVENT"{break}
  if folds==16||l.len()<2||!matches!(l.as_bytes()[0],b' '|b'\t'){invalid(pos)}
  folds+=1;text.push_str(&l[1..]);
 }
 if lines.next()!=Some("END:VCALENDAR")||lines.next().is_some(){invalid(pos)}
 let mut out=String::new();let mut chars=text.chars();let mut n=0;
 while let Some(c)=chars.next(){
  n+=1;if n>256||!ordinary(c){invalid(pos)}
  match c{
   '\\'=>match chars.next(){Some('n'|'N')=>out.push('\n'),Some(x@('\\'|','|';'))=>out.push(x),_=>invalid(pos)},
   ','|';'=>invalid(pos),
   _=>out.push(c)
  }
 }
 out
}
