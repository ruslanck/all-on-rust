// Independent bounded literal RSS parser. Fixed envelope + channel/item
// title text only, no arbitrary XML, resource loading, network or file I/O.
use super::py_rt::{fail,Pos};
fn invalid(pos:Pos)->!{fail(pos,"ValueError: feedparser outside bounded canonical RSS title grammar")}
fn ordinary(c:char)->bool{matches!(c,'\t'|'\n'|'\r'|'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}')}
fn py_space(c:char)->bool{
 matches!(c,'\t'..='\r'|'\u{1c}'..='\u{20}'|'\u{85}'|'\u{a0}'|'\u{1680}'|'\u{2000}'..='\u{200a}'|'\u{2028}'|'\u{2029}'|'\u{202f}'|'\u{205f}'|'\u{3000}')
}
fn finish_title(raw:&str,pos:Pos)->String{
 let mut rest=raw;let mut out=String::new();let mut n=0;
 while !rest.is_empty(){
  let c=rest.chars().next().unwrap();
  n+=1;if n>256||!ordinary(c){invalid(pos)}
  if c=='&'{
   let mut seen=false;
   for (entity,val) in [("&amp;",'&'),("&lt;",'<'),("&gt;",'>'),("&apos;",'\''),("&quot;",'"')]{
    if let Some(tail)=rest.strip_prefix(entity){out.push(val);rest=tail;seen=true;break}
   }
   if !seen{invalid(pos)}
  }else{
   if matches!(c,'<'|'>'){invalid(pos)}
   out.push(c);rest=&rest[c.len_utf8()..];
  }
 }
 out.replace("\r\n","\n").replace('\r',"\n").trim_matches(py_space).to_owned()
}
fn title<'a>(rest:&'a str,pos:Pos)->(String,&'a str){
 let after=rest.strip_prefix("<title>").unwrap_or_else(||invalid(pos));
 let (raw,tail)=after.split_once("</title>").unwrap_or_else(||invalid(pos));
 (finish_title(raw,pos),tail)
}
fn parse(wire:&[u8],pos:Pos)->(String,Vec<String>){
 if wire.len()>16384{invalid(pos)}
 let text=std::str::from_utf8(wire).unwrap_or_else(|_|invalid(pos));
 let rest=text.strip_prefix("<rss version=\"2.0\"><channel>").unwrap_or_else(||invalid(pos));
 let (head,mut rest)=title(rest,pos);let mut items=Vec::new();
 while let Some(tail)=rest.strip_prefix("<item>"){
  if items.len()==16{invalid(pos)}
  let (v,after)=title(tail,pos);
  rest=after.strip_prefix("</item>").unwrap_or_else(||invalid(pos));items.push(v);
 }
 if rest!="</channel></rss>"{invalid(pos)}
 (head,items)
}
pub fn feed_title(wire:&[u8],pos:Pos)->String{parse(wire,pos).0}
pub fn entry_count(wire:&[u8],pos:Pos)->i128{parse(wire,pos).1.len() as i128}
pub fn first_title(wire:&[u8],pos:Pos)->String{
 let (_,items)=parse(wire,pos);items.into_iter().next().unwrap_or_else(||invalid(pos))
}
