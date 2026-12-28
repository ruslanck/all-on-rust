// Immutable bounded planar translation, preserving binary64 evaluation order.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub struct Translation {
    dx: f64,
    dy: f64,
}
fn valid(x: f64) -> bool { x.is_finite() && x.abs() <= 1_000_000.0 }
impl Translation {
    pub fn new(dx: f64, dy: f64, pos: Pos) -> Self {
        if !valid(dx) || !valid(dy) { fail(pos, "affine translation requires finite literal offsets +/-1e6"); }
        Self { dx, dy }
    }
    pub fn apply(&self, x: f64, y: f64, pos: Pos) -> (f64, f64) {
        if !valid(x) || !valid(y) { fail(pos, "affine vector requires finite literal coordinates +/-1e6"); }
        // Keep both zero-valued off-diagonal products: signed zeros matter.
        let px = x * 1.0 + y * 0.0 + self.dx;
        let py = x * 0.0 + y * 1.0 + self.dy;
        (px, py)
    }
}
