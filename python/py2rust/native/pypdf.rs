// Canonical synthetic one-page PDF 1.4 with one Helvetica Tj text run.
// No general PDF parser, stream filters, fonts, actions, resources or I/O.
// Every byte, object offset, stream length, xref and trailer are checked.
use super::py_rt::{fail,Pos};
const HEADER:&[u8]=b"%PDF-1.4\n";
const OBJECTS:[&[u8];4]=[
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
    b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
];
const CONTENT_START:&[u8]=b"BT\n/F1 12 Tf\n72 720 Td\n(";
const CONTENT_END:&[u8]=b") Tj\nET\n";
fn parse(wire:&[u8])->Option<&[u8]>{
    if wire.len()>1024||wire.len()<603{return None}
    let mut expected=Vec::with_capacity(wire.len());
    expected.extend_from_slice(HEADER);
    let mut offsets=[0usize;5];
    for (i,obj) in OBJECTS.into_iter().enumerate(){offsets[i]=expected.len();expected.extend_from_slice(obj)}
    offsets[4]=expected.len();
    // Reject any differing fixed object prefix before even locating text.
    let remain=wire.strip_prefix(expected.as_slice())?;
    let at=remain.windows(CONTENT_START.len()).position(|s|s==CONTENT_START)?+CONTENT_START.len();
    let tail=&remain[at..];
    let end=tail.iter().position(|&b|b==b')')?;
    let text=&tail[..end];
    if !(1..=256).contains(&text.len())||!text.iter().all(|&b|(32..=126).contains(&b)&&!matches!(b,b'('|b')'|b'\\')){return None}
    let len=CONTENT_START.len()+text.len()+CONTENT_END.len();
    expected.extend_from_slice(format!("5 0 obj\n<< /Length {len} >>\nstream\n").as_bytes());
    expected.extend_from_slice(CONTENT_START);expected.extend_from_slice(text);expected.extend_from_slice(CONTENT_END);
    expected.extend_from_slice(b"endstream\nendobj\n");
    let xref=expected.len();
    expected.extend_from_slice(b"xref\n0 6\n0000000000 65535 f \n");
    for offset in offsets{expected.extend_from_slice(format!("{offset:010} 00000 n \n").as_bytes());}
    expected.extend_from_slice(format!("trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").as_bytes());
    if expected!=wire{return None}
    Some(text)
}
pub fn parse_text(wire:&[u8],pos:Pos)->String{
    let text=parse(wire).unwrap_or_else(||fail(pos,"ValueError: pypdf wire outside canonical one-page PDF grammar"));
    String::from_utf8(text.to_vec()).expect("validated ASCII")
}
pub fn page_count(wire:&[u8],pos:Pos)->i128{
    let _=parse(wire).unwrap_or_else(||fail(pos,"ValueError: pypdf wire outside canonical one-page PDF grammar"));
    1
}
