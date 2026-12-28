// Bounded binary64 linear interpolation with explicit ranges; no Python or NumPy runtime.
use super::py_rt::{fail, Pos};
#[derive(Clone)]
pub struct Array(Vec<f64>);
fn finite_integral(v: f64) -> bool {
    v.is_finite() && v.fract() == 0.0 && (-1_000_000.0..=1_000_000.0).contains(&v)
}
impl Array {
    pub fn rescale(values: &[f64], from: [f64; 2], to: [f64; 2], pos: Pos) -> Self {
        let [a,b] = from;
        let [c,d] = to;
        if values.len() > 256 || !from.iter().chain(to.iter()).chain(values.iter()).copied().all(finite_integral) || a > b {
            fail(pos,"mizani: input outside bounded rescale subset");
        }
        // For identical endpoints, avoid a zero denominator and select the
        // right endpoint on equality, as the pinned interpolation API does.
        let slope = if a == b { 0.0 } else { (d-c)/(b-a) };
        let data = values.iter().map(|&x| {
            if x < a { c }
            else if x >= b { d }
            else if x == a { c }
            else {
                // Separate multiply and add, not fused mul_add. All inputs
                // are bounded integral binary64 numbers, so differences exact.
                let offset = slope * (x-a);
                offset + c
            }
        }).collect();
        Self(data)
    }
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at(&self, index: i64, pos: Pos) -> f64 {
        let n = self.0.len() as i128;
        let i = i128::from(index);
        let adjusted = if i < 0 { n+i } else { i };
        if adjusted < 0 || adjusted >= n {
            fail(pos,&format!("IndexError: index {} is out of bounds for axis 0 with size {}",index,n));
        }
        self.0[adjusted as usize]
    }
}
