// Bounded rasterio.transform.from_origin; no GDAL, file accesses, or Python runtime.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub struct Origin {
    coeff: [f64; 6],
}
fn valid(x: f64) -> bool { x.is_finite() && x.abs() <= 1_000_000.0 }
impl Origin {
    pub fn new(west: f64, north: f64, xsize: f64, ysize: f64, ysize_integer: bool, pos: Pos) -> Self {
        if ![west,north,xsize,ysize].iter().all(|&x| valid(x)) {
            fail(pos, "rasterio from_origin requires finite literal bounds and pixel sizes +/-1e6");
        }
        // Python negates ysize before converting to Affine floats. Integer zero
        // negates to integer 0 rather than -0.0. Keep ordered zero products.
        let sy=if ysize_integer && ysize==0.0 {0.0} else {-ysize};
        let a=1.0*xsize+0.0*0.0;
        let b=1.0*0.0+0.0*sy;
        let c=1.0*0.0+0.0*0.0+west;
        let d=0.0*xsize+1.0*0.0;
        let e=0.0*0.0+1.0*sy;
        let f=0.0*0.0+1.0*0.0+north;
        Self {coeff:[a,b,c,d,e,f]}
    }
    pub fn coefficient(&self, n: usize, pos: Pos) -> f64 {
        match self.coeff.get(n) { Some(&v)=>v, None=>fail(pos, "rasterio coefficient index outside a..f") }
    }
    pub fn apply(&self, x: f64, y: f64, pos: Pos) -> (f64,f64) {
        if !valid(x) || !valid(y) { fail(pos,"rasterio transform vector requires finite literal coordinates +/-1e6"); }
        let [a,b,c,d,e,f]=self.coeff;
        (x*a+y*b+c, x*d+y*e+f)
    }
}
