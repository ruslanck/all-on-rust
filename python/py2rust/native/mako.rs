// Restricted literal Mako substitution: no template code execution, parser
// callbacks, imports, file/network loading or arbitrary Python expressions.
use super::py_rt::{fail,Pos};
const INPUT_CAP:usize=65_536;
const OUTPUT_CAP:usize=1_048_576;
const PLACEHOLDER:&str="${name}";
const MAX_PLACEHOLDERS:usize=256;

fn plain(c:char)->bool {
    !matches!(c,'<'|'>'|'#'|'%'|'\\'|'$'|'{'|'}')
        && (!matches!(c,'\u{0}'..='\u{1f}'|'\u{7f}'..='\u{9f}')||matches!(c,'\t'|'\r'|'\n'))
}
pub fn render(source:&str,name:&str,pos:Pos)->String{
    if source.len()>INPUT_CAP{fail(pos,"mako template exceeds 65536 UTF-8 bytes");}
    if name.len()>INPUT_CAP{fail(pos,"mako name exceeds 65536 UTF-8 bytes");}
    let mut count=0usize;
    let mut size=0usize;
    for part in source.split(PLACEHOLDER){
        if !part.chars().all(plain){fail(pos,"mako template outside literal substitution grammar");}
        size=size.checked_add(part.len()).unwrap_or_else(||fail(pos,"mako result exceeds 1048576 UTF-8 bytes"));
        count+=1;
        if count>MAX_PLACEHOLDERS+1{fail(pos,"mako template exceeds 256 placeholders");}
    }
    let slots=count-1;
    size=size.checked_add(slots.checked_mul(name.len()).unwrap_or_else(||fail(pos,"mako result exceeds 1048576 UTF-8 bytes")))
        .unwrap_or_else(||fail(pos,"mako result exceeds 1048576 UTF-8 bytes"));
    if size>OUTPUT_CAP{fail(pos,"mako result exceeds 1048576 UTF-8 bytes");}
    let mut out=String::with_capacity(size);
    for (i,part) in source.split(PLACEHOLDER).enumerate(){
        if i!=0{out.push_str(name);}
        out.push_str(part);
    }
    out
}
