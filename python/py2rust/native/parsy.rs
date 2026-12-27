// Bounded literal full parser, independently implemented; no dynamic grammar.
use super::py_rt::{fail,Pos};
pub fn parse(literal:&str,source:&str,pos:Pos)->String{
 if literal.len()>256||source.len()>256||literal!=source{fail(pos,"ValueError: parsy outside bounded literal full-match grammar")}
 source.to_owned()
}
