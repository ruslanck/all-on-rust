// Native serialization of one checked SVG rectangle element only.
// No arbitrary XML, CSS, document tree, resource access, or rendering.
use super::py_rt::{fail,Pos};
const LIMIT:i128=1_000_000;
pub fn rect(x:i128,y:i128,w:i128,h:i128,fill:&str,pos:Pos)->String{
    if !(-LIMIT..=LIMIT).contains(&x)||!(-LIMIT..=LIMIT).contains(&y)
        ||!(0..=LIMIT).contains(&w)||!(0..=LIMIT).contains(&h){
        fail(pos,"svgwrite rectangle coordinates or dimensions outside subset");
    }
    let b=fill.as_bytes();
    if b.len()!=7||b[0]!=b'#'||!b[1..].iter().all(u8::is_ascii_hexdigit){
        fail(pos,"svgwrite fill must be exact ASCII #RRGGBB");
    }
    format!(r#"<rect fill="{fill}" height="{h}" width="{w}" x="{x}" y="{y}" />"#)
}
