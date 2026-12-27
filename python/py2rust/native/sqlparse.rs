// Independent bounded lexical SELECT splitter; SQL is never evaluated.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone,PartialEq)]
pub struct Names(Rc<[String]>);
impl Names{
 pub fn len(&self)->i128{self.0.len() as i128}
 pub fn at(&self,n:i128,pos:Pos)->String{
  if isize::try_from(n).is_err(){fail(pos,"IndexError: cannot fit 'int' into an index-sized integer")}
  let i=if n<0{self.len()+n}else{n};
  if !(0..self.len()).contains(&i){fail(pos,"IndexError: list index out of range")}
  self.0[i as usize].clone()
 }
 pub fn cells(self)->impl Iterator<Item=String>{(0..self.0.len()).map(move|i|self.0[i].clone())}
 pub fn text(&self)->String{
  let mut out=String::from("[");
  for (i,s) in self.0.iter().enumerate(){
   if i!=0{out.push_str(", ")}
   let q=if s.contains('\'')&&!s.contains('"'){'"'}else{'\''};
   out.push(q);
   for c in s.chars(){
    match c{
     '\t'=>out.push_str("\\t"),'\r'=>out.push_str("\\r"),'\n'=>out.push_str("\\n"),
     c if c==q||c=='\\'=>{out.push('\\');out.push(c)},c=>out.push(c),
    }
   }
   out.push(q);
  }
  out.push(']');out
 }
}
fn ws(b:u8)->bool{matches!(b,b' '|b'\t'|b'\r'|b'\n')}
fn skip(b:&[u8],i:&mut usize){while b.get(*i).is_some_and(|x|ws(*x)){*i+=1}}
fn parse(s:&str)->Option<Vec<String>>{
 if !(1..=4096).contains(&s.len())||!s.is_ascii(){return None}
 let b=s.as_bytes();let mut i=0;let mut result=Vec::new();
 skip(b,&mut i);
 while i<b.len(){
  if result.len()>=16{return None}
  let start=i;
  if !b.get(i..i+6)?.eq_ignore_ascii_case(b"SELECT"){return None}
  i+=6;
  if !b.get(i).is_some_and(|x|ws(*x)){return None}
  skip(b,&mut i);
  if b.get(i)==Some(&b'\''){
   i+=1;let mut count=0;
   loop{
    match *b.get(i)?{
     b'\''=>{i+=1;if b.get(i)==Some(&b'\''){i+=1;}else{break}},
     c if (32..=126).contains(&c)&&c!=b'\\'=>i+=1,
     _=>return None,
    }
    count+=1;if count>128{return None}
   }
  }else{
   let begin=i;
   while b.get(i).is_some_and(u8::is_ascii_digit){i+=1}
   if !(1..=16).contains(&(i-begin)){return None}
  }
  let end=i;
  skip(b,&mut i);
  if i<b.len(){
   if b[i]!=b';'{return None}
   i+=1;result.push(s[start..i].to_owned());skip(b,&mut i);
  }else{result.push(s[start..end].to_owned());}
 }
 if result.is_empty(){None}else{Some(result)}
}
pub fn split(s:&str,pos:Pos)->Names{
 Names(parse(s).unwrap_or_else(||fail(pos,"ValueError: sqlparse outside bounded SELECT sequence")).into())
}
