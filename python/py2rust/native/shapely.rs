// Bounded planar Point.distance. Preserve the reference GEOS binary64
// squared-distance rounding and underflow; do not replace with hypot.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub struct Point { x: f64, y: f64 }

impl Point {
    pub fn new(x: f64, y: f64, pos: Pos) -> Self {
        if !x.is_finite() || !y.is_finite() || x.abs() > 1e6 || y.abs() > 1e6 {
            fail(pos, "Shapely subset requires finite planar coordinates within +/-1000000");
        }
        Self { x, y }
    }
    pub fn distance(&self, other: Self) -> f64 {
        let dx = self.x - other.x;
        let dy = self.y - other.y;
        (dx * dx + dy * dy).sqrt()
    }
}
