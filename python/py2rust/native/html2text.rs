// Strict single paragraph or local fragment-link label. Native independent
// text normalization only; no arbitrary HTML, URL/resource access or I/O.
use super::py_rt::{fail,Pos};
fn invalid(pos:Pos)->!{fail(pos,"ValueError: html2text outside bounded paragraph grammar")}
fn plain(c:char)->bool{
 matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{ff}'|'\u{400}'..='\u{4ff}')
 && !matches!(c,'<'|'>'|'&'|'/'|'\\'|':'|'@'|'['|']'|'`'|'|')
}
fn space(c:char)->bool{matches!(c,' '| '\u{a0}')}
fn label(source:&str,pos:Pos)->&str{
 let body=source.strip_prefix("<p>").and_then(|b|b.strip_suffix("</p>")).unwrap_or_else(||invalid(pos));
 if let Some(link)=body.strip_prefix("<a href=\"#"){
  let (id,rest)=link.split_once("\">").unwrap_or_else(||invalid(pos));
  let b=id.as_bytes();if !(1..=32).contains(&b.len())||!b[0].is_ascii_lowercase()||!b[1..].iter().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||matches!(c,b'_'|b'-')){invalid(pos)}
  rest.strip_suffix("</a>").unwrap_or_else(||invalid(pos))
 }else{body}
}
pub fn paragraph(source:&str,bodywidth:i128,pos:Pos)->String{
 let max=match bodywidth{78=>64,0=>256,_=>invalid(pos)};
 if source.len()>4096{invalid(pos)}
 let label=label(source,pos);let mut count=0;
 for c in label.chars(){count+=1;if count>max||!plain(c){invalid(pos)}}
 // The one admitted text node can have only ASCII or non-breaking spaces.
 // Normalize interior runs, discard leading, retain at most one trailing.
 let mut text=String::new();let mut pending=false;
 for c in label.chars(){if space(c){if !text.is_empty(){pending=true;}continue}if pending{text.push(' ');pending=false;}text.push(c);}
 if pending{text.push(' ');}
 // For this alphabet, Markdown list-style escapes apply solely at the
 // start of the normalized one-line text (no backslashes or line breaks).
 let b=text.as_bytes();
 let at=if b.starts_with(b"+ ")||b.starts_with(b"- ")||b.starts_with(b"--"){Some(0)}else{
  let n=b.iter().take_while(|c|c.is_ascii_digit()).count();
  if n>0&&b.get(n..n+2)==Some(b". "){Some(n)}else{None}
 };
 if let Some(at)=at{text.insert(at,'\\');}
 if bodywidth==78{
  // Short default-width output cannot wrap. Default list-like unescaped
  // leading '-' or single leading '*' is not rewrapped/trimmed by reference.
  let skip=text.starts_with('-')||(text.starts_with('*')&&!text.starts_with("**"));
  if !skip&&text.ends_with(' '){text.pop();}
  text.push_str("\n\n");
 }else{text.push('\n');}
 text
}
