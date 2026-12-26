// Native text conversion of one bounded CSS compound selector to XPath.
// This module constructs a string only; it has no XPath evaluator or DOM.
use super::py_rt::{fail,Pos};

fn name_first(b:u8)->bool { b.is_ascii_alphabetic() || b==b'_' }
fn name_rest(b:u8)->bool { b.is_ascii_alphanumeric() || matches!(b,b'_'|b'-') }
fn identifier(s:&str,at:&mut usize)->Result<String,&'static str>{
    let bytes=s.as_bytes();
    if bytes.get(*at).is_none_or(|b|!name_first(*b)) {
        return Err("expected simple ASCII CSS identifier");
    }
    let start=*at;*at+=1;
    while *at<bytes.len() && name_rest(bytes[*at]) {*at+=1;}
    if *at-start>64 {return Err("CSS identifier exceeds 64 bytes");}
    Ok(s[start..*at].to_owned())
}
fn translate(s:&str)->Result<String,&'static str>{
    if s.is_empty() || s.len()>1024 || !s.is_ascii() {
        return Err("selector must be ASCII of 1..1024 bytes");
    }
    let bytes=s.as_bytes();
    let mut at=0;
    let tag=match bytes[0] {
        b'*'=>{at=1;"*".to_owned()},
        b'.'|b'#'=>"*".to_owned(),
        c if name_first(c)=>identifier(s,&mut at)?,
        _=>return Err("expected tag, universal or class/id qualifier"),
    };
    let mut count=0;
    let mut cond:Option<String>=None;
    while at<bytes.len() {
        let marker=bytes[at];
        if !matches!(marker,b'.'|b'#') {return Err("only class/id qualifiers allowed");}
        at+=1;count+=1;
        if count>16 {return Err("selector exceeds 16 qualifiers");}
        let value=identifier(s,&mut at)?;
        let next=if marker==b'#' {
            format!("@id = '{value}'")
        } else {
            format!("@class and contains(@class, '{value}') and contains(concat(' ', normalize-space(@class), ' '), ' {value} ')")
        };
        // GenericTranslator combines conditions in source order using
        // parenthesized, left-associative conjunctions.
        cond=Some(match cond {None=>next,Some(old)=>format!("({old}) and ({next})")});
    }
    let mut out=format!("descendant-or-self::{tag}");
    if let Some(c)=cond {out.push('[');out.push_str(&c);out.push(']');}
    Ok(out)
}

pub fn css_to_xpath(s:String,pos:Pos)->String{
    translate(&s).unwrap_or_else(|e|fail(pos,&format!("cssselect restricted selector error: {e}")))
}
