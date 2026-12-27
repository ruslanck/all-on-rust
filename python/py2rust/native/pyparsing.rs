// Independent bounded Word(nums) token recognition, not a general parser or
// callback/grammar engine. Source bytes and parse_all checked at runtime.
use super::py_rt::{fail,Pos};
fn ws(c:u8)->bool{matches!(c,b' '|b'\t'|b'\n'|b'\r')}
fn parse(source:&str,parse_all:bool)->Option<&str>{
 let b=source.as_bytes();if !(1..=1024).contains(&b.len())||!b.iter().all(|&c|(32..=126).contains(&c)||ws(c)){return None}
 let start=b.iter().take_while(|&&c|ws(c)).count();
 let n=b[start..].iter().take_while(|c|c.is_ascii_digit()).count();
 if !(1..=64).contains(&n){return None}
 let end=start+n;
 if parse_all&&!b[end..].iter().all(|&c|ws(c)){return None}
 Some(&source[start..end])
}
fn checked(source:&str,parse_all:bool,pos:Pos)->&str{
 parse(source,parse_all).unwrap_or_else(||fail(pos,"ValueError: pyparsing outside bounded Word(nums) grammar"))
}
pub fn token(source:&str,parse_all:bool,pos:Pos)->String{checked(source,parse_all,pos).to_owned()}
pub fn count(source:&str,parse_all:bool,pos:Pos)->i128{let _=checked(source,parse_all,pos);1}
