// One exact simple emphasis tag with bounded literal text, independently authored.
// No general HTML, attributes, nesting, resource access, links or files.
use super::py_rt::{fail,Pos};
fn invalid(pos:Pos)->!{fail(pos,"ValueError: markdownify outside bounded single emphasis tag grammar")}
fn plain(c:char)->bool{
 matches!(c,'\u{20}'..='\u{7e}'|'\u{a1}'..='\u{ff}'|'\u{400}'..='\u{4ff}')
 && !matches!(c,'<'|'>'|'&'|'/'|'\\'|':'|'@'|'['|']'|'`')
}
pub fn markdownify(source:&str,pos:Pos)->String{
 if source.len()>4096{invalid(pos)}
 let (mut body,marker)=[("<strong>","</strong>","**"),("<b>","</b>","**"),("<em>","</em>","*"),("<i>","</i>","*")]
  .into_iter().find_map(|(start,end,marker)|source.strip_prefix(start)?.strip_suffix(end).map(|s|(s,marker)))
  .unwrap_or_else(||invalid(pos));
 let mut decoded=String::new();let mut count=0usize;
 while !body.is_empty(){
  count+=1;if count>256{invalid(pos)}
  if body.starts_with('&'){
   let (entity,c)=[("&amp;",'&'),("&quot;",'"'),("&#39;",'\'')].into_iter()
    .find(|(e,_)|body.starts_with(e)).unwrap_or_else(||invalid(pos));
   decoded.push(c);body=&body[entity.len()..];
  }else{
   let c=body.chars().next().unwrap();
   if !plain(c){invalid(pos)}
   decoded.push(c);body=&body[c.len_utf8()..];
  }
 }
 let core=decoded.trim_matches(' ');if core.is_empty(){return String::new()}
 let mut result=String::new();
 if decoded.starts_with(' '){result.push(' ')}
 result.push_str(marker);
 let mut space=false;
 for c in core.chars(){
  if c==' '{space=true;continue}
  if space{result.push(' ');space=false;}
  if matches!(c,'*'|'_'){result.push('\\');}
  result.push(c);
 }
 result.push_str(marker);
 if decoded.ends_with(' '){result.push(' ')}
 result
}
