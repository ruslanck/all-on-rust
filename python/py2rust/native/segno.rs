// Restricted Segno projections of the shared genuine QR1-L byte mask0 encoder.
// Matrix rows are ordinary integer lists, not stored QR/bytearray objects.
use super::py_rt::{fail, IntList, Pos};
fn matrix(data:&[u8],pos:Pos)->[[bool;21];21] {
    super::py_qr_v1::encode_with_padding(data,true).unwrap_or_else(|message|fail(pos,&format!("Segno subset QR error: {message}")))
}
pub fn cell(data:&[u8],row:usize,col:usize,pos:Pos)->i128 {
    i128::from(matrix(data,pos)[row][col])
}
pub fn row(data:&[u8],row:usize,pos:Pos)->IntList {
    IntList::new(matrix(data,pos)[row].iter().map(|&bit|i128::from(bit)).collect())
}
pub fn len(data:&[u8],pos:Pos)->i128 {
    let _=matrix(data,pos);21
}
