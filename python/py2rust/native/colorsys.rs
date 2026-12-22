// RGB to HSV using CPython 3.12.16 floating-point operation order.
// Only finite f64 inputs in [0,1] are supported; no int coercion.
// Return None outside this deliberate native subset.
#[derive(Clone, Copy, PartialEq, PartialOrd, Debug)]
pub struct Hsv(pub f64, pub f64, pub f64);

pub fn rgb_to_hsv(r: f64, g: f64, b: f64) -> Option<Hsv> {
    if ![r, g, b].iter().all(|v| v.is_finite() && *v >= 0.0 && *v <= 1.0) {
        return None;
    }
    // Python max/min select the first item on ties, preserving signed zero.
    let mut maxc = r;
    let mut minc = r;
    for c in [g, b] {
        if c > maxc { maxc = c; }
        if c < minc { minc = c; }
    }
    let rangec = maxc - minc;
    if minc == maxc {
        return Some(Hsv(0.0, 0.0, maxc));
    }
    let s = rangec / maxc;
    let rc = (maxc - r) / rangec;
    let gc = (maxc - g) / rangec;
    let bc = (maxc - b) / rangec;
    let h = if r == maxc {
        bc - gc
    } else if g == maxc {
        (2.0 + rc) - bc
    } else {
        (4.0 + gc) - rc
    };
    // Match Python's float modulo with positive divisor 1.0.
    // In particular, zero has the divisor's positive sign.
    let mut hue = (h / 6.0) % 1.0;
    if hue < 0.0 { hue += 1.0; }
    if hue == 0.0 { hue = 0.0; }
    Some(Hsv(hue, s, maxc))
}
