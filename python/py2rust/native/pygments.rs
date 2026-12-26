// Bounded lexer for simple integer assignment fragments only. No Python evaluation.
use super::py_rt::{fail,Pos};

type Token<'a> = (&'static str,&'a str);
fn name_start(b:u8)->bool{ b.is_ascii_lowercase() }
fn name_rest(b:u8)->bool{ b.is_ascii_lowercase() || b.is_ascii_digit() || b==b'_' }
fn forbidden(s:&str)->bool {
    matches!(s,
        "abs"|"aiter"|"all"|"and"|"any"|"as"|"assert"|"async"|"await"|"bin"|
        "bool"|"break"|"breakpoint"|"bytearray"|"bytes"|"callable"|"chr"|"class"|"classmethod"|"cls"|
        "compile"|"complex"|"continue"|"def"|"del"|"delattr"|"dict"|"dir"|"divmod"|"elif"|
        "else"|"enumerate"|"eval"|"except"|"filter"|"finally"|"float"|"for"|"format"|"from"|
        "frozendict"|"frozenset"|"getattr"|"global"|"globals"|"hasattr"|"hash"|"hex"|"id"|"if"|
        "import"|"in"|"input"|"int"|"is"|"isinstance"|"issubclass"|"iter"|"lambda"|"len"|
        "list"|"locals"|"map"|"max"|"memoryview"|"min"|"next"|"nonlocal"|"not"|"object"|
        "oct"|"open"|"or"|"ord"|"pass"|"pow"|"print"|"property"|"raise"|"range"|
        "repr"|"return"|"reversed"|"round"|"self"|"sentinel"|"set"|"setattr"|"slice"|"sorted"|
        "staticmethod"|"str"|"sum"|"super"|"try"|"tuple"|"type"|"vars"|"while"|"with"|
        "yield"|"zip")
}
fn ws<'a>(s:&'a str,at:&mut usize,out:&mut Vec<Token<'a>>) {
    let start=*at;
    while s.as_bytes().get(*at).is_some_and(|b| matches!(b,b' '|b'\t')) { *at+=1; }
    if start!=*at { out.push(("Token.Text",&s[start..*at])); }
}
fn line<'a>(s:&'a str,out:&mut Vec<Token<'a>>) -> Option<()> {
    let b=s.as_bytes();let mut at=0;
    ws(s,&mut at,out);
    let start=at;
    if !b.get(at).is_some_and(|&c|name_start(c)){return None;}
    at+=1;
    while b.get(at).is_some_and(|&c|name_rest(c)){at+=1;}
    if at-start>64 || forbidden(&s[start..at]) {return None;}
    out.push(("Token.Name",&s[start..at]));
    ws(s,&mut at,out);
    if b.get(at)!=Some(&b'='){return None;}
    out.push(("Token.Operator",&s[at..at+1]));at+=1;
    ws(s,&mut at,out);
    if b.get(at).is_some_and(|c|matches!(c,b'+'|b'-')){
        out.push(("Token.Operator",&s[at..at+1]));at+=1;
    }
    let start=at;
    while b.get(at).is_some_and(u8::is_ascii_digit){at+=1;}
    if at==start || at-start>64 || (at-start>1 && b[start]==b'0'){return None;}
    out.push(("Token.Literal.Number.Integer",&s[start..at]));
    ws(s,&mut at,out);
    if at!=b.len(){return None;}
    out.push(("Token.Text.Whitespace","\n"));
    Some(())
}
fn lex(s:&str,pos:Pos)->Vec<(String,String)> {
    if !s.is_ascii() || s.is_empty() || s.len()>4096 {
        fail(pos,"pygments literal must be ASCII 1..4096 bytes");
    }
    let source=s.replace("\r\n","\n").replace('\r',"\n");
    let source=source.strip_suffix('\n').unwrap_or(&source);
    let mut out=Vec::new();
    for (i,s) in source.split('\n').enumerate(){
        if i>=16 || line(s,&mut out).is_none(){
            fail(pos,"pygments literal outside bounded assignment grammar");
        }
    }
    out.into_iter().map(|(t,v)|(t.to_owned(),v.to_owned())).collect()
}
pub fn len(s:&str,pos:Pos)->i128{lex(s,pos).len() as i128}
fn token(s:&str,index:i128,pos:Pos)->(String,String) {
    let tokens=lex(s,pos);let n=tokens.len() as i128;
    let i=if index<0 {n+index}else{index};
    if i<0 || i>=n{fail(pos,"pygments token index out of range");}
    tokens.into_iter().nth(i as usize).unwrap()
}
pub fn token_text(s:&str,index:i128,pos:Pos)->String {token(s,index,pos).1}
pub fn token_type(s:&str,index:i128,pos:Pos)->String {token(s,index,pos).0}
