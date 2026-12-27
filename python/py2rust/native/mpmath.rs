// Independent bounded positive integer binary square root, exact integer arithmetic.
use super::py_rt::{fail,Pos};
#[derive(Clone)]
pub struct Mpf{n:u32,dps:u8}
#[derive(Clone)]
pub struct Root{mantissa:u128,shift:u32,dps:u8}
pub fn mpf(n:u32,dps:u8,pos:Pos)->Mpf{
 if !(1..=1000000).contains(&n)||!(10..=17).contains(&dps){
  fail(pos,"ValueError: mpmath outside bounded integer or precision")
 }
 Mpf{n,dps}
}
impl Mpf{
 pub fn text(&self)->String{format!("{}.0",self.n)}
 pub fn sqrt(&self,_pos:Pos)->Root{
  // p=round((dps+1)*log2(10)), fixed exact precision values for 10..17.
  let p=[37_u32,40,43,47,50,53,56,60][(self.dps-10) as usize];
  let e=(31-self.n.leading_zeros())/2;
  let shift=p-1-e;
  let a=(self.n as u128)<<(2*shift);
  let q=a.isqrt();
  // Integer a: midpoint (q+1/2)^2=q*q+q+1/4 is never an integer.
  let mantissa=q+u128::from(a-q*q>q);
  Root{mantissa,shift,dps:self.dps}
 }
}
impl Root{
 pub fn text(&self)->String{
  let den=1_u128<<self.shift;
  let mut e10=0_u32;
  while self.mantissa>=den*10_u128.pow(e10+1){e10+=1;}
  let frac=(self.dps as u32)-1-e10;
  let mul=self.mantissa*10_u128.pow(frac);
  let mut digits=mul/den;
  let rem=mul%den;
  if 2*rem>den||(2*rem==den&&digits%2==1){digits+=1;}
  let s=digits.to_string();
  let point=s.len()-(frac as usize);
  let mut out=String::from(&s[..point]);
  out.push('.');
  let tail=s[point..].trim_end_matches('0');
  if tail.is_empty(){out.push('0')}else{out.push_str(tail)}
  out
 }
}
