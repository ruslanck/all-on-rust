// Bounded validation and declaration metadata projection, not a general CSS
// tokenizer. No selector execution, URL handling, style application or I/O.
use super::py_rt::{fail, Pos};

const CAP: usize = 4096;
const MAX_DECLS: usize = 64;
const TOKEN: usize = 128;
fn ws(c: char) -> bool { matches!(c, ' ' | '\t' | '\n') }
fn start_ident(c:u8)->bool { c.is_ascii_alphabetic() || c==b'_' }
fn continue_ident(c:u8)->bool { start_ident(c)||c.is_ascii_digit()||c==b'-' }

fn ident(s:&str)->bool {
    let b=s.as_bytes();
    if b.is_empty() || b.len()>TOKEN {return false;}
    let n=if start_ident(b[0]) {1}
          else if b[0]==b'-' && b.len()>=2 && (start_ident(b[1]) || b[1]==b'-') {2}
          else {return false;};
    b[n..].iter().all(|&x|continue_ident(x))
}
fn value(s:&str)->bool {
    if s.is_empty() || s.len()>TOKEN { return false; }
    if ident(s) { return true; }
    if let Some(h)=s.strip_prefix('#') {
        return matches!(h.len(),3|4|6|8) && h.bytes().all(|b|b.is_ascii_hexdigit());
    }
    let b=s.as_bytes();
    let mut i=usize::from(matches!(b[0], b'+'|b'-'));
    let begin=i;
    while i<b.len()&&b[i].is_ascii_digit(){i+=1;}
    let int_digits=i-begin;
    if b.get(i)==Some(&b'.') {
        i+=1;let begin=i;
        while i<b.len()&&b[i].is_ascii_digit(){i+=1;}
        if i==begin{return false;}
    } else if int_digits==0 {return false;}
    let tail=&s[i..];
    tail.is_empty()||tail=="%"||ident(tail)
}
#[derive(Clone)]
struct Declaration { name:String, important:bool, line:i128, column:i128 }
pub struct Declarations { items:Vec<Declaration>, pos:Pos }
impl Declarations {
    pub fn len(&self)->i128 { self.items.len() as i128 }
    fn get(&self, index:i128)->&Declaration {
        let n=self.items.len() as i128;
        let i=if index<0 { index.checked_add(n).unwrap_or(i128::MIN) } else {index};
        if i<0||i>=n{fail(self.pos,"tinycss2 declaration index outside bounds");}
        &self.items[i as usize]
    }
    pub fn name(&self,i:i128)->String{self.get(i).name.clone()}
    pub fn lower_name(&self,i:i128)->String{self.get(i).name.to_ascii_lowercase()}
    pub fn important(&self,i:i128)->bool{self.get(i).important}
    pub fn source_line(&self,i:i128)->i128{self.get(i).line}
    pub fn source_column(&self,i:i128)->i128{self.get(i).column}
}
pub fn parse(source:&str,pos:Pos)->Declarations {
    if source.len()>CAP || !source.bytes().all(|b|matches!(b,b'\t'|b'\n'|b'\r'|12|0x20..=0x7e)){
        fail(pos,"tinycss2 CSS outside byte/character limits");
    }
    let doc=source.replace("\r\n","\n").replace(['\r','\x0c'],"\n");
    let mut items=Vec::new();
    let mut offset=0usize;
    for segment in doc.split(';'){
        let lead=segment.len()-segment.trim_start_matches(ws).len();
        let st=segment.trim_matches(ws);
        let at=offset+lead;
        offset+=segment.len()+1;
        if st.is_empty(){continue;}
        if items.len()==MAX_DECLS{fail(pos,"tinycss2 declaration limit exceeded");}
        let Some((name,body))=st.split_once(':') else{fail(pos,"tinycss2 missing declaration colon");};
        let name=name.trim_matches(ws);
        if !ident(name){fail(pos,"tinycss2 invalid simple property name");}
        let body=body.trim_matches(ws);
        let (token,important)=if let Some((token,flag))=body.split_once('!'){
            if !flag.trim_matches(ws).eq_ignore_ascii_case("important"){fail(pos,"tinycss2 invalid important flag");}
            (token.trim_matches(ws),true)
        }else{(body,false)};
        if !value(token){fail(pos,"tinycss2 value outside bounded single-token grammar");}
        let prefix=&doc[..at];
        let line=prefix.bytes().filter(|&b|b==b'\n').count()+1;
        let column=prefix.rsplit('\n').next().unwrap().len()+1;
        items.push(Declaration{name:name.to_owned(),important,line:line as i128,column:column as i128});
    }
    Declarations{items,pos}
}
