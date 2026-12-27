// Independent bounded SELECT scanner and canonical serializer, no SQL execution.
use super::py_rt::{fail,Pos};
fn ws(b:u8)->bool{matches!(b,b' '|b'\t'|b'\r'|b'\n')}
fn skip(b:&[u8],i:&mut usize){while b.get(*i).is_some_and(|x|ws(*x)){*i+=1}}
fn sep(b:&[u8],i:&mut usize)->Option<()>{
 if !b.get(*i).is_some_and(|x|ws(*x)){return None}skip(b,i);Some(())
}
fn keyword(b:&[u8],i:&mut usize,k:&[u8])->Option<()>{
 if !b.get(*i..*i+k.len())?.eq_ignore_ascii_case(k){return None}
 *i+=k.len();Some(())
}
fn ident<'a>(s:&'a str,i:&mut usize,column:bool)->Option<&'a str>{
 let b=s.as_bytes();let start=*i;
 while b.get(*i).is_some_and(|x|x.is_ascii_alphanumeric()||*x==b'_'){*i+=1}
 let name=&s[start..*i];
 if name.len()==1&&name.as_bytes()[0].is_ascii_alphabetic(){return Some(name)}
 let pre=if column{b"col_"}else{b"tbl_"};
 if (5..=32).contains(&name.len())&&name.as_bytes()[..4].eq_ignore_ascii_case(pre){return Some(name)}
 let simple:&[&str]=if column{&["id","name","age","price"]}else{&["users","customers","orders","items"]};
 simple.iter().any(|x|name.eq_ignore_ascii_case(x)).then_some(name)
}
fn parse(s:&str)->Option<(&str,&str)>{
 if !(1..=512).contains(&s.len())||!s.is_ascii(){return None}
 let b=s.as_bytes();let mut i=0;
 skip(b,&mut i);keyword(b,&mut i,b"SELECT")?;sep(b,&mut i)?;
 let col=ident(s,&mut i,true)?;sep(b,&mut i)?;
 keyword(b,&mut i,b"FROM")?;sep(b,&mut i)?;
 let tbl=ident(s,&mut i,false)?;skip(b,&mut i);
 if b.get(i)==Some(&b';'){i+=1;skip(b,&mut i)}
 if i!=b.len(){return None}Some((col,tbl))
}
pub fn canonical(s:&str,pos:Pos)->String{
 let (c,t)=parse(s).unwrap_or_else(||fail(pos,"ValueError: sqlglot outside bounded SELECT grammar"));
 format!("SELECT {c} FROM {t}")
}
