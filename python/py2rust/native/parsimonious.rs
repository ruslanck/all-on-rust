// Independent bounded PEG ordered choice parser. Two literal alternatives,
// exact complete parse, no arbitrary grammar, callbacks, execution or I/O.
use super::py_rt::{fail,Pos};
fn invalid(pos:Pos)->!{fail(pos,"ValueError: parsimonious outside bounded literal ordered-choice grammar")}
fn plain(c:char)->bool{
 matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}')&&!matches!(c,'"'|'\\')
}
fn check(s:&str,cap:usize,pos:Pos){
 if s.is_empty()||s.chars().count()>cap||!s.chars().all(plain){invalid(pos)}
}
fn parse<'a>(grammar:&str,input:&'a str,pos:Pos)->&'a str{
 if grammar.len()>527||input.len()>1024{invalid(pos)}
 let body=grammar.strip_prefix("start = \"").and_then(|s|s.strip_suffix('"')).unwrap_or_else(||invalid(pos));
 let (a,b)=body.split_once("\" / \"").unwrap_or_else(||invalid(pos));
 check(a,64,pos);check(b,64,pos);check(input,256,pos);
 // PEG choice commits to the first successful prefix, not longest or
 // full-match retry. parse() then requires the complete source consumed.
 let selected=if input.starts_with(a){a}else if input.starts_with(b){b}else{invalid(pos)};
 if selected.len()!=input.len(){invalid(pos)}
 input
}
pub fn text(grammar:&str,input:&str,pos:Pos)->String{parse(grammar,input,pos).to_owned()}
pub fn start(grammar:&str,input:&str,pos:Pos)->i128{parse(grammar,input,pos);0}
pub fn end(grammar:&str,input:&str,pos:Pos)->i128{parse(grammar,input,pos).chars().count() as i128}
