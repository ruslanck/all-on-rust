// WGS84 distance along equator (non-antipodal) or one meridian.
// This intentionally is not a general ellipsoidal inverse geodesic solver.
use crate::py_rt::{fail, Pos};
const A: f64 = 6378137.0;
const F: f64 = 1.0 / 298.257223563;
const E2: f64 = F * (2.0 - F);
const DEG: f64 = std::f64::consts::PI / 180.0;
const N: usize = 1024;

fn meridian_radius(phi: f64) -> f64 {
    let sin = phi.sin();
    let w = 1.0 - E2 * sin * sin;
    A * (1.0 - E2) / (w * w.sqrt())
}

pub fn distance(lat1: f64, lon1: f64, lat2: f64, lon2: f64, pos: Pos) -> f64 {
    if ![lat1, lon1, lat2, lon2].iter().all(|v| v.is_finite())
        || lat1.abs() > 80.0 || lat2.abs() > 80.0
        || lon1.abs() > 180.0 || lon2.abs() > 180.0 {
        fail(pos, "geographiclib subset requires finite latitudes +/-80 and longitudes +/-180");
    }
    let lon_delta = (lon2 - lon1).abs();
    if lat1 == 0.0 && lat2 == 0.0 && lon_delta <= 170.0 {
        return A * (lon_delta * DEG);
    }
    if lon1 != lon2 {
        fail(pos, "geographiclib subset permits one meridian or equator separation <=170 degrees");
    }
    let low = lat1.min(lat2) * DEG;
    let span = (lat2 - lat1).abs() * DEG;
    if span == 0.0 { return 0.0; }
    let h = span / N as f64;
    let mut sum = 0.0;
    let mut c = 0.0;
    // Simpson quadrature of meridional arc radius, compensated summation.
    for i in 0..=N {
        let w = if i == 0 || i == N { 1.0 } else if i % 2 == 0 { 2.0 } else { 4.0 };
        let term = w * meridian_radius(low + i as f64 * h);
        let y = term - c;
        let t = sum + y;
        c = (t - sum) - y;
        sum = t;
    }
    // Compute with span (not h) to avoid early underflow on tiny intervals.
    (span / 3.0) * (sum / N as f64)
}
