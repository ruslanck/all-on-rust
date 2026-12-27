// Independent bounded nonnegative integer univariate polynomial and differentiation.
use super::py_rt::{fail,Pos};
use std::rc::Rc;
#[derive(Clone)]
pub struct Symbol(Rc<str>);
#[derive(Clone)]
pub struct Poly{symbol:Option<Symbol>,coeff:[u64;9]}
impl Symbol{
 pub fn text(&self)->String{self.0.to_string()}
}
pub fn symbol(name:&str,pos:Pos)->Symbol{
 let b=name.as_bytes();
 if !(1..=16).contains(&b.len())||!b[0].is_ascii_lowercase()
    ||!b[1..].iter().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||*c==b'_')
    ||matches!(name,"abs"|"aiter"|"all"|"and"|"anext"|"any"|"as"|"ascii"|"assert"|"async"|"await"|"bin"|"bool"|"break"|"breakpoint"|"bytearray"|"bytes"|"callable"|"chr"|"class"|"classmethod"|"compile"|"complex"|"continue"|"copyright"|"credits"|"def"|"del"|"delattr"|"dict"|"dir"|"divmod"|"elif"|"else"|"enumerate"|"eval"|"except"|"exec"|"exit"|"filter"|"finally"|"float"|"for"|"format"|"from"|"frozenset"|"getattr"|"global"|"globals"|"hasattr"|"hash"|"help"|"hex"|"id"|"if"|"import"|"in"|"input"|"int"|"is"|"isinstance"|"issubclass"|"iter"|"lambda"|"len"|"license"|"list"|"locals"|"map"|"max"|"memoryview"|"min"|"next"|"nonlocal"|"not"|"object"|"oct"|"open"|"or"|"ord"|"pass"|"pow"|"print"|"property"|"quit"|"raise"|"range"|"repr"|"return"|"reversed"|"round"|"set"|"setattr"|"slice"|"sorted"|"staticmethod"|"str"|"sum"|"super"|"try"|"tuple"|"type"|"vars"|"while"|"with"|"yield"|"zip"){
  fail(pos,"ValueError: sympy outside bounded public symbol")
 }
 Symbol(Rc::from(name))
}
pub fn add(symbol:Option<Symbol>,terms:&[(u8,u64)],pos:Pos)->Poly{
 if !(1..=32).contains(&terms.len()){fail(pos,"ValueError: sympy outside bounded Add")}
 let mut coeff=[0_u64;9];
 for &(d,c) in terms{
  if d>8||c>1000000||(d>0&&symbol.is_none()){fail(pos,"ValueError: sympy outside bounded monomial")}
  coeff[d as usize]+=c;
 }
 Poly{symbol,coeff}
}
impl Poly{
 pub fn text(&self)->String{
  let mut out=String::new();
  for d in (0..=8).rev(){
   let c=self.coeff[d];if c==0{continue}
   if !out.is_empty(){out.push_str(" + ")}
   if d==0{out.push_str(&c.to_string());continue}
   if c!=1{out.push_str(&c.to_string());out.push('*')}
   out.push_str(&self.symbol.as_ref().expect("bounded polynomial symbol").0);
   if d>1{out.push_str("**");out.push_str(&d.to_string())}
  }
  if out.is_empty(){"0".to_owned()}else{out}
 }
 pub fn diff(&self,variable:&Symbol,pos:Pos)->Poly{
  if self.symbol.as_ref().is_some_and(|s|s.0!=variable.0){
   fail(pos,"ValueError: sympy derivative variable outside bounded polynomial")
  }
  let mut coeff=[0_u64;9];
  for d in 1..=8{
   coeff[d-1]=self.coeff[d].checked_mul(d as u64)
    .unwrap_or_else(||fail(pos,"OverflowError: sympy bounded derivative coefficient"));
  }
  Poly{symbol:self.symbol.clone(),coeff}
 }
}
