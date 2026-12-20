mod py_rt {
    use std::io::{self, Write};

    pub type Pos = (usize, usize);

    pub fn fail(pos: Pos, message: &str) -> ! {
        let _ = writeln!(
            io::stderr().lock(),
            "{}:{}:{}: runtime error: {message}",
            super::PY_SOURCE, pos.0, pos.1,
        );
        std::process::exit(1)
    }

    pub fn read<T: Clone>(slot: &Option<T>, name: &str, pos: Pos) -> T {
        slot.clone().unwrap_or_else(|| {
            fail(pos, &format!("name {name:?} is not initialized"))
        })
    }

    // Components are private: all publicly constructed values are finite.
    // Do not collapse ±0.0: their sign determines the side of phase's branch cut.
    #[derive(Clone, Copy, PartialEq)]
    pub struct Complex { re: f64, im: f64 }

    pub fn complex(re: f64, im: f64, pos: Pos) -> Complex {
        if !(re.is_finite() && im.is_finite()) {
            fail(pos, "complex components must be finite in this subset");
        }
        Complex { re, im }
    }

    impl Complex {
        pub fn phase(self, pos: Pos) -> f64 {
            let a = self.im.atan2(self.re);
            // CPython 3.12/glibc reports range error if a nonzero angle
            // underflows to signed zero; exact axis zeros are not an error.
            if a == 0.0 && self.im != 0.0 {
                fail(pos, "cmath.phase range error: nonzero angle underflowed to zero");
            }
            a
        }
        pub fn neg(self) -> Self { Self { re: -self.re, im: -self.im } }
        pub fn add(self, b: Self, p: Pos) -> Self { complex(self.re+b.re, self.im+b.im, p) }
        pub fn sub(self, b: Self, p: Pos) -> Self { complex(self.re-b.re, self.im-b.im, p) }
        pub fn truth(self) -> bool { self.re != 0.0 || self.im != 0.0 }
        pub fn text(self) -> String {
            fn part(x: f64) -> String {
                let f = fstr(x);
                f.strip_suffix(".0").unwrap_or(&f).to_owned()
            }
            if self.re == 0.0 && !self.re.is_sign_negative() {
                format!("{}j", part(self.im))
            } else {
                let sign = if self.im.is_sign_negative() { "" } else { "+" };
                format!("({}{}{}j)", part(self.re), sign, part(self.im))
            }
        }
    }

    fn checked(value: Option<i128>, pos: Pos) -> i128 {
        value.unwrap_or_else(|| fail(pos, "integer is outside the supported signed 128-bit range"))
    }

    pub fn add(a: i128, b: i128, pos: Pos) -> i128 { checked(a.checked_add(b), pos) }
    pub fn sub(a: i128, b: i128, pos: Pos) -> i128 { checked(a.checked_sub(b), pos) }
    pub fn mul(a: i128, b: i128, pos: Pos) -> i128 { checked(a.checked_mul(b), pos) }
    pub fn neg(a: i128, pos: Pos) -> i128 { checked(a.checked_neg(), pos) }
    pub fn abs(a: i128, pos: Pos) -> i128 { checked(a.checked_abs(), pos) }

    pub fn fraction_pair(n: i128, d: i128, pos: Pos) -> (i128, i128) {
        if d == 0 { fail(pos, "ZeroDivisionError: fractions.Fraction denominator is zero"); }
        // MIN has no positive signed counterpart. Reduce the magnitudes first:
        // even MIN / MIN is representable (1/1).
        let (num, den) = (n.unsigned_abs(), d.unsigned_abs());
        let (mut a, mut b) = (num, den);
        while b != 0 { (a, b) = (b, a % b); }
        let (num, den) = (num / a, den / a);
        let negative = (n < 0) != (d < 0);
        let numerator = if negative && num == i128::MIN.unsigned_abs() {
            i128::MIN
        } else {
            let value = i128::try_from(num)
                .unwrap_or_else(|_| fail(pos, "reduced Fraction numerator is outside i128"));
            if negative { -value } else { value }
        };
        let denominator = i128::try_from(den)
            .unwrap_or_else(|_| fail(pos, "reduced Fraction denominator is outside i128"));
        (numerator, denominator)
    }

    pub fn floor_div(a: i128, b: i128, pos: Pos) -> i128 {
        if b == 0 { fail(pos, "integer division by zero"); }
        let q = checked(a.checked_div(b), pos);
        let r = a % b;
        if r != 0 && (r < 0) != (b < 0) { q - 1 } else { q }
    }

    pub fn modulo(a: i128, b: i128, pos: Pos) -> i128 {
        if b == 0 { fail(pos, "integer modulo by zero"); }
        if b == -1 { return 0; }
        let r = a % b;
        if r != 0 && (r < 0) != (b < 0) { r + b } else { r }
    }

    pub fn pow(mut base: i128, exponent: i128, pos: Pos) -> i128 {
        if exponent < 0 { fail(pos, "negative integer powers are not in the supported subset"); }
        let mut exponent = exponent as u128;
        let mut value = 1_i128;
        while exponent != 0 {
            if exponent & 1 != 0 { value = mul(value, base, pos); }
            exponent >>= 1;
            if exponent != 0 { base = mul(base, base, pos); }
        }
        value
    }

    pub fn int_div(a: i128, b: i128, pos: Pos) -> f64 {
        if b == 0 { fail(pos, "division by zero"); }
        let negative = (a < 0) != (b < 0);
        if a == 0 { return if negative { -0.0 } else { 0.0 }; }

        // Normalize the exact ratio and round the significand once to nearest-even.
        // The shifted values and doubled remainder below fit in u128.
        let (a, b) = (a.unsigned_abs(), b.unsigned_abs());
        let mut e = b.leading_zeros() as i32 - a.leading_zeros() as i32;
        let less = if e >= 0 { a < (b << e) } else { (a << -e) < b };
        if less { e -= 1; }
        let (a, b) = if e >= 0 { (a, b << e) } else { (a << -e, b) };
        let mut rem = a - b;
        let mut sig = 1_u64;
        for _ in 0..52 {
            sig <<= 1;
            rem <<= 1;
            if rem >= b {
                rem -= b;
                sig |= 1;
            }
        }
        rem <<= 1;
        if rem > b || (rem == b && sig & 1 == 1) { sig += 1; }
        let value = sig as f64 * 2.0_f64.powi(e - 52);
        if negative { -value } else { value }
    }

    pub fn float_div(a: f64, b: f64, pos: Pos) -> f64 {
        if b == 0.0 { fail(pos, "division by zero"); }
        a / b
    }

    pub fn float_to_int(a: f64, pos: Pos) -> i128 {
        let bound = 2.0_f64.powi(127);
        if !a.is_finite() || a < -bound || a >= bound {
            fail(pos, "number is outside the supported signed 128-bit range");
        }
        a as i128
    }

    pub fn sqrt(a: f64, pos: Pos) -> f64 {
        if a < 0.0 { fail(pos, "math.sqrt domain error"); }
        a.sqrt()
    }

    pub fn isqrt(a: i128, pos: Pos) -> i128 {
        if a < 0 { fail(pos, "math.isqrt domain error"); }
        let n = a as u128;
        if n < 2 { return a; }
        let bits = u128::BITS - n.leading_zeros();
        let mut x = 1_u128 << ((bits + 1) / 2);
        loop {
            let y = (x + n / x) / 2;
            if y >= x { return x as i128; }
            x = y;
        }
    }

    // The converter selects a helper using the nonempty display's length.
    pub fn median_int_odd(mut values: Vec<i128>) -> i128 {
        values.sort_unstable();
        values[values.len() / 2]
    }

    pub fn median_int_even(mut values: Vec<i128>) -> f64 {
        values.sort_unstable();
        let mid = values.len() / 2;
        let (a, b) = (values[mid - 1], values[mid]);
        // Add exactly before rounding. Casting both operands first loses
        // precision on cancellation and may give the wrong tie rounding.
        // Dividing the correctly rounded sum by two changes only its exponent
        // (a nonzero sum has magnitude at least one, so no underflow).
        if let Some(sum) = a.checked_add(b) {
            (sum as f64) / 2.0
        } else if a >= 0 {
            // Same-sign overflow. The positive sum always fits in u128.
            ((a as u128 + b as u128) as f64) / 2.0
        } else if let Some(magnitude) = a.unsigned_abs().checked_add(b.unsigned_abs()) {
            -(magnitude as f64) / 2.0
        } else {
            // Only MIN + MIN reaches -2^128.
            i128::MIN as f64
        }
    }

    pub fn median_float(mut values: Vec<f64>, pos: Pos) -> f64 {
        if values.iter().any(|x| !x.is_finite()) {
            fail(pos, "statistics.median requires finite float elements");
        }
        // Stable numeric order: Python treats -0.0 and +0.0 as equal.
        values.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let mid = values.len() / 2;
        if values.len() % 2 == 1 {
            values[mid]
        } else {
            // Match Python's addition followed by division, even if the
            // intermediate sum of two finite values overflows to infinity.
            (values[mid - 1] + values[mid]) / 2.0
        }
    }

    pub fn fstr(value: f64) -> String {
        if value.is_nan() { return "nan".to_owned(); }
        if value == f64::INFINITY { return "inf".to_owned(); }
        if value == f64::NEG_INFINITY { return "-inf".to_owned(); }
        let raw = format!("{value:?}");
        if let Some((mantissa, exponent)) = raw.split_once('e') {
            if let Ok(exp) = exponent.parse::<i32>() {
                return format!("{mantissa}e{exp:+03}");
            }
        }
        raw
    }

    pub fn print(values: &[String], sep: &str, end: &str) {
        let mut out = io::stdout().lock();
        for (i, value) in values.iter().enumerate() {
            if i != 0 { out.write_all(sep.as_bytes()).expect("stdout write failed"); }
            out.write_all(value.as_bytes()).expect("stdout write failed");
        }
        out.write_all(end.as_bytes()).expect("stdout write failed");
    }

    pub struct Range {
        current: Option<i128>,
        stop: i128,
        step: i128,
    }

    pub fn range(start: i128, stop: i128, step: i128, pos: Pos) -> Range {
        if step == 0 { fail(pos, "range step cannot be zero"); }
        Range { current: Some(start), stop, step }
    }

    impl Iterator for Range {
        type Item = i128;

        fn next(&mut self) -> Option<i128> {
            let cur = self.current?;
            if (self.step > 0 && cur >= self.stop) || (self.step < 0 && cur <= self.stop) {
                self.current = None;
                return None;
            }
            self.current = cur.checked_add(self.step);
            Some(cur)
        }
    }
}
