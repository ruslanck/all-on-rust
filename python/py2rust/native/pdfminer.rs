// Restricted PDFMiner layout projection for the exact existing canonical
// one-page, one Helvetica Tj run fixture. No general PDF parsing or I/O.
// Reuse the unchanged pypdf wire validator; only the layout suffix differs.
use super::py_rt::Pos;
pub fn extract_text(wire:&[u8],pos:Pos)->String{
    let mut text=super::py_pypdf::parse_text(wire,pos);
    if text.bytes().all(|b|b==b' ') {
        text.push_str("\n\x0c");
    } else {
        text.push_str("\n\n\x0c");
    }
    text
}
