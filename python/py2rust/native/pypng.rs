// Restricted PyPNG projections. The shared bounded PNG decoder validates
// the complete wire even when the reference read() yields rows lazily.
use super::py_bytes::Bytes;
use super::py_rt::{fail, IntList, Pos};
fn decode(wire: &Bytes, pos: Pos) -> super::py_png_decode::Image {
    super::py_png_decode::decode(wire.as_slice(), 1)
        .unwrap_or_else(|message| fail(pos, &format!("PyPNG subset PNG error: {message}")))
}
pub fn dimension(wire: Bytes, axis: usize, pos: Pos) -> i128 {
    let image = decode(&wire, pos);
    match axis { 0 => image.width as i128, 1 => image.height as i128, _ => unreachable!() }
}
pub fn flag(wire: Bytes, alpha: bool, pos: Pos) -> bool {
    let _image = decode(&wire, pos);
    !alpha
}
pub fn metadata(wire: Bytes, field: usize, pos: Pos) -> i128 {
    let _image = decode(&wire, pos);
    match field { 0 => 1, 1 => 8, 2 => 0, _ => unreachable!() }
}
pub fn row(wire: Bytes, index: i128, pos: Pos) -> IntList {
    let image = decode(&wire, pos);
    let count = image.height as i128;
    let index = if index < 0 { count + index } else { index };
    if !(0..count).contains(&index) { fail(pos, "IndexError: list index out of range"); }
    let start = index as usize * image.width;
    IntList::new(image.pixels[start..start+image.width].iter().map(|&v| i128::from(v)).collect())
}
