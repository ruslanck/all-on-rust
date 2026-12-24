// A single Cartesian polyline in SVG; independent Rust implementation of
// the documented default figure rectangle and data margins. No Python,
// Matplotlib, fonts, GUI, external assets or libraries at runtime.
use super::py_rt::{fail, IntList, Pos};
use std::fmt::Write as FmtWrite;
use std::io::Write as IoWrite;
use std::fs::OpenOptions;

const MAX_POINTS: usize = 127;
const MAX_COORD: f64 = 1_000_000.0;
const LEFT: f64 = 57.6;
const TOP: f64 = 41.472;
const WIDTH: f64 = 357.12;
const HEIGHT: f64 = 266.112;

pub enum Input { Numbers(Vec<f64>), Ints(IntList) }

impl Input {
    fn snapshot(self, pos: Pos) -> Vec<f64> {
        let values = match self {
            Self::Numbers(values) => values,
            Self::Ints(list) => {
                if !(2..=MAX_POINTS as i128).contains(&list.len()) {
                    fail(pos, "ValueError: pyplot.plot requires 2..127 points per axis in this subset");
                }
                list.iter_live().map(|n| n as f64).collect()
            }
        };
        if !(2..=MAX_POINTS).contains(&values.len()) {
            fail(pos, "ValueError: pyplot.plot requires 2..127 points per axis in this subset");
        }
        if values.iter().any(|v| !v.is_finite() || v.abs() > MAX_COORD) {
            fail(pos, "ValueError: pyplot.plot coordinates must be finite with abs(value) <= 1000000");
        }
        values
    }
}

fn bounds(data: &[f64], pos: Pos) -> (f64,f64) {
    let mut lo = data.iter().copied().fold(f64::INFINITY, f64::min);
    let mut hi = data.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let size = lo.abs().max(hi.abs());
    if lo == hi {
        // Default linear-axis nonsingular expansion then 5% padding. The
        // extremely small constant case bypasses near-underflow arithmetic.
        if size < 1e21 * f64::MIN_POSITIVE {
            lo = -0.05;
            hi = 0.05;
        } else {
            lo -= size * 0.05;
            hi += size * 0.05;
        }
    } else if hi - lo < 1e-6 * size.max(1.0) {
        fail(pos, "ValueError: pyplot.plot nonconstant axis span is too small for this subset");
    }
    let margin = 0.05 * (hi-lo);
    (lo-margin, hi+margin)
}

pub struct Plot { x: Vec<f64>, y: Vec<f64>, xb: (f64,f64), yb: (f64,f64) }

pub fn plot(x_arg: Input, y_arg: Input, pos: Pos) -> Plot {
    // Rust evaluates both argument expressions first, left to right. An IntList
    // is an alias passed as a handle until here; take an owned snapshot once.
    let x = x_arg.snapshot(pos);
    let y = y_arg.snapshot(pos);
    if x.len() != y.len() {
        fail(pos, "ValueError: pyplot.plot x and y must have the same number of points");
    }
    let xb = bounds(&x, pos);
    let yb = bounds(&y, pos);
    Plot { x, y, xb, yb }
}

fn lerp(bounds: (f64,f64), fraction: f64) -> f64 {
    bounds.0 + (bounds.1-bounds.0) * fraction
}

fn fraction(v: f64, bounds: (f64,f64)) -> f64 {
    (v-bounds.0)/(bounds.1-bounds.0)
}

fn tick(v: f64) -> String {
    // Simple deterministic readable labels, not Matplotlib's locator or font.
    if v == 0.0 { return "0".to_owned(); }
    if v.abs() < 0.001 || v.abs() >= 10000.0 { return format!("{v:.3e}"); }
    let t = format!("{v:.6}");
    t.trim_end_matches('0').trim_end_matches('.').to_owned()
}

impl Plot {
    fn svg(&self) -> String {
        let mut out = String::new();
        out.push_str("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"460.8pt\" height=\"345.6pt\" viewBox=\"0 0 460.8 345.6\" version=\"1.1\">\n<rect width=\"460.8\" height=\"345.6\" fill=\"white\"/>\n<defs><clipPath id=\"plot-area\"><rect x=\"57.6\" y=\"41.472\" width=\"357.12\" height=\"266.112\"/></clipPath></defs>\n");
        out.push_str("<rect x=\"57.6\" y=\"41.472\" width=\"357.12\" height=\"266.112\" fill=\"none\" stroke=\"#000000\" stroke-width=\"0.8\"/>\n");
        for i in 0..=4 {
            let f = f64::from(i)/4.0;
            let px = LEFT + WIDTH*f;
            let py = TOP + HEIGHT*(1.0-f);
            let btm = TOP + HEIGHT;
            let x_label = tick(lerp(self.xb,f));
            let y_label = tick(lerp(self.yb,f));
            writeln!(out,"<path d=\"M {px:.6} {btm:.6} l 0 3.5\" stroke=\"#000000\" stroke-width=\"0.8\"/>").unwrap();
            writeln!(out,"<text x=\"{px:.6}\" y=\"{:.6}\" font-family=\"sans-serif\" font-size=\"8\" text-anchor=\"middle\">{x_label}</text>",btm+13.0).unwrap();
            writeln!(out,"<path d=\"M {LEFT:.6} {py:.6} l -3.5 0\" stroke=\"#000000\" stroke-width=\"0.8\"/>").unwrap();
            writeln!(out,"<text x=\"{:.6}\" y=\"{:.6}\" font-family=\"sans-serif\" font-size=\"8\" text-anchor=\"end\">{y_label}</text>",LEFT-6.0, py+2.7).unwrap();
        }
        out.push_str("<path id=\"data-line\" d=\"");
        for (i,(x,y)) in self.x.iter().zip(&self.y).enumerate() {
            let px = LEFT + WIDTH*fraction(*x,self.xb);
            let py = TOP + HEIGHT*(1.0-fraction(*y,self.yb));
            let command = if i == 0 { "M" } else { " L" };
            write!(out,"{command} {px:.6} {py:.6}").unwrap();
        }
        out.push_str("\" clip-path=\"url(#plot-area)\" style=\"fill: none; stroke: #1f77b4; stroke-width: 1.5; stroke-linecap: square; stroke-linejoin: round\"/>\n</svg>\n");
        out
    }

    pub fn savefig(self, pos: Pos) {
        // Build and validate the bounded document before creating any file.
        let svg = self.svg();
        // create_new is atomic and refuses *all* existing names, including
        // dangling symlinks. No path is taken from the input Python document.
        let mut file = OpenOptions::new().write(true).create_new(true).open("out.svg")
            .unwrap_or_else(|_| fail(pos, "OSError: pyplot.savefig requires a new exclusive out.svg (cannot open output)"));
        file.write_all(svg.as_bytes())
            .unwrap_or_else(|_| fail(pos, "OSError: pyplot.savefig could not finish writing new out.svg"));
    }
}
