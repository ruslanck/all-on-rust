// Bounded EPSG:4326 -> EPSG:3857 spherical Pseudo-Mercator projection.
// EPSG method 1024, sphere radius equal to WGS84 semi-major axis.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub struct Transformer;

impl Transformer {
    pub fn from_crs() -> Self { Self }

    pub fn transform(&self, lon: f64, lat: f64, pos: Pos) -> (f64, f64) {
        if !lon.is_finite() || !lat.is_finite()
            || lon.abs() > 180.0 || lat.abs() > 85.0511287798066 {
            fail(pos, "pyproj subset requires finite longitude +/-180 and latitude +/-85.0511287798066");
        }
        let deg = std::f64::consts::PI / 180.0;
        let x = 6378137.0 * (lon * deg);
        let y = 6378137.0 * (lat * deg).tan().asinh();
        // PROJ's pipeline canonicalizes zero, including signed input,
        // and degrees that underflow when converted to radians.
        (if x == 0.0 { 0.0 } else { x }, if y == 0.0 { 0.0 } else { y })
    }
}
