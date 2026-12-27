// Independent bounded scanner for a single uninitialized int declaration.
// No general C AST, preprocessor, compiler, or evaluation.
use super::py_rt::{fail,Pos};
fn ws(b:u8)->bool{matches!(b,b' '|b'\t'|b'\n')}
fn parse(s:&str)->Option<&str>{
 if !(1..=256).contains(&s.len())||!s.is_ascii(){return None}
 let b=s.as_bytes();let mut i=0;
 while i<b.len()&&ws(b[i]){i+=1}
 if !b[i..].starts_with(b"int"){return None}
 i+=3;if i>=b.len()||!ws(b[i]){return None}
 while i<b.len()&&ws(b[i]){i+=1}
 let start=i;
 if i>=b.len()||!b[i].is_ascii_lowercase(){return None}
 i+=1;
 while i<b.len()&&(b[i].is_ascii_lowercase()||b[i].is_ascii_digit()||b[i]==b'_'){i+=1}
 let name=&s[start..i];
 if name.len()>64||matches!(name,"int"|"auto"|"break"|"case"|"char"|"const"|"continue"|"default"|"do"|"double"|"else"|"enum"|"extern"|"float"|"for"|"goto"|"if"|"long"|"register"|"return"|"short"|"signed"|"sizeof"|"static"|"struct"|"switch"|"typedef"|"union"|"unsigned"|"void"|"volatile"|"while"|"inline"|"restrict"|"asm"|"alignas"|"alignof"|"bool"|"constexpr"|"false"|"nullptr"|"static_assert"|"thread_local"|"true"|"typeof"|"typeof_unqual"){return None}
 while i<b.len()&&ws(b[i]){i+=1}
 if b.get(i)!=Some(&b';'){return None}
 i+=1;while i<b.len()&&ws(b[i]){i+=1}
 if i!=b.len(){return None}Some(name)
}
pub fn name(s:&str,pos:Pos)->String{
 parse(s).unwrap_or_else(||fail(pos,"ValueError: pycparser outside bounded int declaration")).to_owned()
}
