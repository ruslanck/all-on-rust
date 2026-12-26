// A one-run glyph projection for the exact canonical native pypdf wire.
// This is not a general PDF glyph/layout or table extraction implementation.
use super::py_rt::{fail,Pos};
pub fn count(wire:&[u8],pos:Pos)->i128 {
    super::py_pypdf::parse_text(wire,pos).len() as i128
}
fn index(text:&str,idx:i128,pos:Pos)->usize {
    let n=text.len() as i128;
    if idx < -n || idx >= n { fail(pos,"IndexError: pdfplumber glyph index out of range"); }
    (if idx<0 { n+idx } else { idx }) as usize
}
pub fn glyph(wire:&[u8],idx:i128,pos:Pos)->String {
    let text=super::py_pypdf::parse_text(wire,pos);
    char::from(text.as_bytes()[index(&text,idx,pos)]).to_string()
}

// Geometry follows only from the validated fixed font and single baseline.
// Helvetica ascent/descent unit scaling and PDF page top origin.
pub fn coord(wire:&[u8],idx:i128,field:&str,pos:Pos)->f64 {
    let text=super::py_pypdf::parse_text(wire,pos);
    let _=index(&text,idx,pos);
    let font=12.0_f64;
    let y0=720.0_f64 + (-207.0_f64 * 0.001_f64) * font;
    let y1=y0 + font;
    match field {
        "y0" => y0,
        "y1" => y1,
        "top"|"doctop" => 792.0_f64-y1,
        "bottom" => 792.0_f64-y0,
        "height"|"size" => y1-y0,
        _ => fail(pos,"ValueError: pdfplumber unsupported glyph field"),
    }
}
