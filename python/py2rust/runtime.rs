mod py_rt {
    use std::io::{self, Write};

    pub type Pos = (usize, usize);

    // CPython 3.12 treats only literal spaces and tabs as indentation; LF
    // starts a new line. In particular, CR is content even when followed by LF.
    pub fn dedent(text: String) -> String {
        let horizontal = |b: u8| b == b' ' || b == b'\t';
        let mut margin: Option<&[u8]> = None;
        let mut has_blank_indent = false;
        for line in text.split('\n') {
            let prefix = line.bytes().take_while(|&b| horizontal(b)).count();
            if prefix == line.len() {
                has_blank_indent |= prefix != 0;
            } else {
                let indent = &line.as_bytes()[..prefix];
                margin = Some(match margin {
                    None => indent,
                    Some(old) => &old[..old.iter().zip(indent).take_while(|(a, b)| a == b).count()],
                });
            }
        }
        let count = margin.map_or(0, |m| m.len());
        if count == 0 && !has_blank_indent { return text; }
        let mut out = String::with_capacity(text.len());
        for segment in text.split_inclusive('\n') {
            let line = segment.strip_suffix('\n').unwrap_or(segment);
            if !line.bytes().all(horizontal) {
                // All removed bytes are ASCII, hence count is a UTF-8 boundary.
                out.push_str(&line[count..]);
            }
            if segment.ends_with('\n') { out.push('\n'); }
        }
        out
    }

    // The compiler emits one constant per distinct IntEnum value in each
    // declaration. Aliases refer to that first constant, never a new name.
    pub struct IntEnumMember {
        pub name: &'static str,
        pub value: i128,
    }

    // Top-level dataclass declarations have unique names in this subset. The
    // translator resolves field indexes statically; values are read-only and
    // cheap to alias. No dynamic Python class or dictionary is involved.
    #[derive(PartialEq)]
    pub struct IntRecordSchema {
        pub name: &'static str,
        pub fields: &'static [&'static str],
    }

    #[derive(Clone, PartialEq)]
    pub struct IntRecord {
        schema: &'static IntRecordSchema,
        values: std::rc::Rc<[i128]>,
    }

    impl IntRecord {
        pub fn new<const N: usize>(schema: &'static IntRecordSchema, values: [i128; N]) -> Self {
            Self { schema, values: std::rc::Rc::from(values) }
        }
        pub fn int_at(&self, index: usize) -> i128 { self.values[index] }
    }

    impl std::fmt::Display for IntRecord {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            write!(f, "{}(", self.schema.name)?;
            for (i, (name, value)) in self.schema.fields.iter().zip(self.values.iter()).enumerate() {
                if i != 0 { f.write_str(", ")?; }
                write!(f, "{name}={value}")?;
            }
            f.write_str(")")
        }
    }

    // Namespace display follows construction order, but namespace equality
    // compares mappings. Keep both views; clones share the read-only storage.
    struct NamespaceFields {
        ordered: Vec<(&'static str, i128)>,
        by_name: std::collections::BTreeMap<&'static str, i128>,
    }

    #[derive(Clone)]
    pub struct IntNamespace(std::rc::Rc<NamespaceFields>);

    impl IntNamespace {
        pub fn new(ordered: Vec<(&'static str, i128)>) -> Self {
            let by_name = ordered.iter().copied().collect();
            Self(std::rc::Rc::new(NamespaceFields { ordered, by_name }))
        }

        // The frontend statically checks that this public field exists on
        // every accepted control-flow path; there are no field mutations.
        pub fn int_field(&self, name: &str) -> i128 { self.0.by_name[name] }
    }

    impl PartialEq for IntNamespace {
        fn eq(&self, other: &Self) -> bool { self.0.by_name == other.0.by_name }
    }

    impl std::fmt::Display for IntNamespace {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("namespace(")?;
            for (i, (name, value)) in self.0.ordered.iter().enumerate() {
                if i != 0 { f.write_str(", ")?; }
                write!(f, "{name}={value}")?;
            }
            f.write_str(")")
        }
    }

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

    // Decimal.as_tuple() returns a heterogeneous named tuple; it is not a
    // formatted string or an approximate real number. Digits are always 0..=9.
    #[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
    pub struct Digits(Vec<u8>);

    impl Digits {
        pub fn len(&self) -> i128 { self.0.len() as i128 }
        pub fn at(&self, index: i128, pos: Pos) -> i128 {
            let i = if index < 0 { self.len() + index } else { index };
            if !(0..self.len()).contains(&i) { fail(pos, "IndexError: tuple index out of range"); }
            i128::from(self.0[i as usize])
        }
    }

    impl std::fmt::Display for Digits {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("(")?;
            for (i, digit) in self.0.iter().enumerate() {
                if i > 0 { f.write_str(", ")?; }
                write!(f, "{digit}")?;
            }
            if self.0.len() == 1 { f.write_str(",")?; }
            f.write_str(")")
        }
    }

    #[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
    pub struct DecimalTuple { pub sign: i128, pub digits: Digits, pub exponent: i128 }

    impl DecimalTuple { pub fn len(&self) -> i128 { 3 } }

    impl std::fmt::Display for DecimalTuple {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            write!(f, "DecimalTuple(sign={}, digits={}, exponent={})",
                   self.sign, self.digits, self.exponent)
        }
    }

    pub fn decimal_tuple(text: &str, pos: Pos) -> DecimalTuple {
        const EMAX: i128 = 999_999_999_999_999_999;    // CPython 64-bit _decimal
        const ETINY: i128 = -1_999_999_999_999_999_997;
        const RANGE: &str = "InvalidOperation: Decimal outside the 64-bit CPython exponent range";
        const SYNTAX: &str = "InvalidOperation: invalid finite decimal syntax";
        // CPython also accepts some alternate spellings; exclude them explicitly
        // rather than treating a sign/underscore/Unicode digit as an ordinary zero.
        if !text.is_ascii() || text.bytes().any(|b| b.is_ascii_whitespace() || b == b'_') {
            fail(pos, "unsupported Decimal spelling: use ASCII digits without whitespace or underscores");
        }
        let b = text.as_bytes();
        let negative = b.first() == Some(&b'-');
        let mut i = usize::from(negative || b.first() == Some(&b'+'));
        if b.get(i).is_some_and(|x| x.is_ascii_alphabetic()) {
            let special = text[i..].to_ascii_lowercase();
            if special == "inf" || special == "infinity"
                || ["nan", "snan"].iter().any(|p|
                    special.strip_prefix(p).is_some_and(|s| s.bytes().all(|c| c.is_ascii_digit()))) {
                fail(pos, "unsupported non-finite Decimal: finite values only");
            }
        }
        let (mut digits, mut frac, mut dot, mut any_digit) = (Vec::new(), 0_i128, false, false);
        while let Some(&c) = b.get(i) {
            if c.is_ascii_digit() {
                any_digit = true;
                if dot { frac += 1; }
                if !digits.is_empty() || c != b'0' { digits.push(c - b'0'); }
            } else if c == b'.' && !dot {
                dot = true;
            } else { break; }
            i += 1;
        }
        if !any_digit { fail(pos, SYNTAX); }
        if digits.is_empty() { digits.push(0); }
        let mut explicit = 0_i128;
        if matches!(b.get(i), Some(b'e' | b'E')) {
            i += 1;
            let neg_exp = b.get(i) == Some(&b'-');
            if neg_exp || b.get(i) == Some(&b'+') { i += 1; }
            let exp = &b[i..];
            if exp.is_empty() || !exp.iter().all(u8::is_ascii_digit) { fail(pos, SYNTAX); }
            for &d in exp {
                explicit = explicit.checked_mul(10).and_then(|v| v.checked_add(i128::from(d - b'0')))
                    .unwrap_or_else(|| fail(pos, RANGE));
            }
            if neg_exp { explicit = -explicit; }
        } else if i != b.len() { fail(pos, SYNTAX); }
        let exponent = explicit.checked_sub(frac).unwrap_or_else(|| fail(pos, RANGE));
        // Enforce the stored exponent's lower bound and the adjusted exponent's
        // upper bound *after* applying fractional scale, even for signed zero.
        if exponent < ETINY || exponent > EMAX - (digits.len() as i128 - 1) { fail(pos, RANGE); }
        DecimalTuple { sign: i128::from(negative), digits: Digits(digits), exponent }
    }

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

    // A name holds a shared Python list, not a copied Vec. Borrow inside
    // each operation, after all argument expressions (possibly nested pops).
    #[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
    pub struct IntList(std::rc::Rc<std::cell::RefCell<Vec<i128>>>);

    impl IntList {
        pub fn new(items: Vec<i128>) -> Self {
            Self(std::rc::Rc::new(std::cell::RefCell::new(items)))
        }
        // Ordinary assignment clones the Rc (an alias). copy.copy instead
        // snapshots the Vec in its existing order and wraps it in a fresh Rc.
        // All supported elements are immutable exact integers.
        pub fn shallow_copy(&self) -> Self {
            Self::new(self.0.borrow().as_slice().to_vec())
        }
        pub fn len(&self) -> i128 { self.0.borrow().len() as i128 }
        pub fn iter_live(self) -> IntStream {
            IntStream { source: IntSource::LiveList(self, 0), remaining: i64::MAX }
        }
        pub fn at(&self, index: i128, pos: Pos) -> i128 {
            let items = self.0.borrow();
            let n = items.len() as i128;
            let i = if index < 0 { n + index } else { index };
            if !(0..n).contains(&i) { fail(pos, "IndexError: list index out of range"); }
            items[i as usize]
        }
        fn rise(items: &mut [i128], mut i: usize, item: i128) {
            while i > 0 {
                let parent = (i - 1) / 2;
                if item >= items[parent] { break; }
                items[i] = items[parent];
                i = parent;
            }
            items[i] = item;
        }
        pub fn push(&self, item: i128) {
            let mut items = self.0.borrow_mut();
            let i = items.len();
            items.push(item);
            Self::rise(&mut items, i, item);
        }
        pub fn pop(&self, pos: Pos) -> i128 {
            let mut items = self.0.borrow_mut();
            let last = items.pop().unwrap_or_else(|| fail(pos, "IndexError: index out of range"));
            let n = items.len();
            if n == 0 { return last; }
            let result = items[0];
            // CPython sinks the hole to a leaf, choosing the right child on
            // ties, before allowing the last item to rise to its final place.
            // An early-stop heap repair differs on some non-heap inputs.
            let mut i = 0;
            while i < n / 2 {
                let mut child = 2 * i + 1;
                if child + 1 < n && items[child + 1] <= items[child] { child += 1; }
                items[i] = items[child];
                i = child;
            }
            Self::rise(&mut items, i, last);
            result
        }
    }

    impl std::fmt::Display for IntList {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            write!(f, "{:?}", self.0.borrow().as_slice())
        }
    }

    enum IntSource {
        Repeat(i128),
        Display(std::vec::IntoIter<i128>),
        LiveList(IntList, usize),
    }

    // One concrete state for the whole chain. Two-argument islice only stops
    // earlier; after validating each limit in source order it can share this
    // counter. Deep nesting does not generate deep Rust types or wrappers.
    // The counters match signed 64-bit CPython regardless of Rust pointer width.
    pub struct IntStream {
        source: IntSource,
        remaining: i64,
    }

    impl IntStream {
        pub fn from_display(items: Vec<i128>) -> Self {
            Self { source: IntSource::Display(items.into_iter()), remaining: i64::MAX }
        }
    }

    impl Iterator for IntStream {
        type Item = i128;

        fn next(&mut self) -> Option<i128> {
            if self.remaining == 0 { return None; }
            let value = match &mut self.source {
                IntSource::Repeat(value) => Some(*value),
                IntSource::Display(items) => items.next(),
                IntSource::LiveList(list, cursor) => {
                    // Keep the original object's cursor, not a snapshot.
                    // Release the borrow before the loop body can mutate it.
                    let value = list.0.borrow().get(*cursor).copied();
                    if value.is_some() { *cursor += 1; }
                    value
                }
            };
            self.remaining = if value.is_some() { self.remaining - 1 } else { 0 };
            value
        }
    }

    pub fn repeat_int(value: i128, times: i128, pos: Pos) -> IntStream {
        let n = i64::try_from(times)
            .unwrap_or_else(|_| fail(pos, "OverflowError: repeat count does not fit signed 64 bits"));
        IntStream { source: IntSource::Repeat(value), remaining: n.max(0) }
    }

    pub fn islice_int(mut source: IntStream, stop: i128, pos: Pos) -> IntStream {
        if !(0..=i128::from(i64::MAX)).contains(&stop) {
            fail(pos, "ValueError: islice stop must be between zero and sys.maxsize");
        }
        source.remaining = source.remaining.min(stop as i64);
        source
    }

    // The translator checks the function signature and evaluates all items and
    // the initializer before this call. Iterator::fold does not call step on [].
    pub fn reduce_int(step: fn(i128, i128) -> i128, items: Vec<i128>, initial: i128) -> i128 {
        items.into_iter().fold(initial, step)
    }

    // Keep insertion order independently of HashMap's iteration order. On any
    // supported Rust target a Vec length (and hence any frequency) fits i128.
    pub struct IntCounts(Vec<(i128, i128)>);

    pub fn counter_int(items: Vec<i128>) -> IntCounts {
        let mut positions = std::collections::HashMap::<i128, usize>::new();
        let mut counts = Vec::new();
        for item in items {
            let i = *positions.entry(item).or_insert_with(|| {
                counts.push((item, 0));
                counts.len() - 1
            });
            counts[i].1 += 1;
        }
        IntCounts(counts)
    }

    impl IntCounts {
        pub fn most_common(mut self, n: i128) -> CountPairs {
            // Clamp *before* converting: Python accepts n above usize::MAX.
            let take = n.clamp(0, self.0.len() as i128) as usize;
            if take > 0 {
                // Stable: equal frequencies retain their first-seen order.
                self.0.sort_by_key(|&(_, count)| std::cmp::Reverse(count));
            }
            self.0.truncate(take);
            CountPairs(std::rc::Rc::new(self.0))
        }
    }

    // A real list of pairs, not its printed representation. No mutation or
    // identity operation on this result is in the accepted Python subset.
    #[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
    pub struct CountPairs(std::rc::Rc<Vec<(i128, i128)>>);

    #[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
    pub struct CountPair((i128, i128));

    impl CountPairs {
        pub fn len(&self) -> i128 { self.0.len() as i128 }
        pub fn at(&self, index: i128, pos: Pos) -> CountPair {
            let len = self.len();
            let i = if index < 0 { len + index } else { index };
            if !(0..len).contains(&i) { fail(pos, "IndexError: list index out of range"); }
            CountPair(self.0[i as usize])
        }
    }

    impl CountPair {
        pub fn len(&self) -> i128 { 2 }
        pub fn at(&self, index: i128, pos: Pos) -> i128 {
            let (item, count) = self.0;
            match index {
                0 | -2 => item, 1 | -1 => count,
                _ => fail(pos, "IndexError: tuple index out of range"),
            }
        }
    }

    impl std::fmt::Display for CountPair {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            let (item, count) = self.0;
            write!(f, "({item}, {count})")
        }
    }

    impl std::fmt::Display for CountPairs {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("[")?;
            for (i, &pair) in self.0.iter().enumerate() {
                if i != 0 { f.write_str(", ")?; }
                write!(f, "{}", CountPair(pair))?;
            }
            f.write_str("]")
        }
    }

    // Default bounds only. Follow CPython's midpoint choices even when an
    // unsorted input has no useful insertion point. Do not repair or sort it.
    pub fn bisect_int(values: Vec<i128>, target: i128, after_equals: bool) -> i128 {
        let (mut lo, mut hi) = (0, values.len());
        while lo < hi {
            let mid = lo + (hi - lo) / 2;
            let go_right = if after_equals { values[mid] <= target } else { values[mid] < target };
            if go_right { lo = mid + 1; } else { hi = mid; }
        }
        lo as i128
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
