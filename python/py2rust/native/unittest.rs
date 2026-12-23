// Direct TestCase().assertEqual only; no Python runtime, runner or objects.
use super::py_rt::{fail, IntList, Pos};

const MAX_STRING_BYTES: usize = 65_536;
const MAX_LIST_ITEMS: i128 = 4_096;

pub fn assert_int(a: i128, b: i128, pos: Pos) {
    if a != b {
        fail(pos, &format!("AssertionError: {a} != {b}"));
    }
}

pub fn assert_str(a: String, b: String, pos: Pos) {
    if a.len() > MAX_STRING_BYTES || b.len() > MAX_STRING_BYTES {
        fail(pos, "unittest string exceeds 65536 UTF-8 bytes");
    }
    if a == b { return; }
    // Report the first different code point, not byte offset; no full strings
    // or unbounded CPython ndiff. A proper prefix fails at its end.
    let index = a.chars().zip(b.chars()).take_while(|(x,y)| x == y).count();
    fail(pos, &format!("AssertionError: strings differ at character index {index} (lengths {} and {})",
                       a.chars().count(), b.chars().count()));
}

pub fn assert_list(a: IntList, b: IntList, pos: Pos) {
    let n = a.len();
    let m = b.len();
    if n > MAX_LIST_ITEMS || m > MAX_LIST_ITEMS {
        fail(pos, "unittest list exceeds 4096 items");
    }
    // Both arguments have already finished evaluation; aliases read current
    // contents, including mutations by the second argument.
    for i in 0..n.min(m) {
        let x = a.at(i, pos);
        let y = b.at(i, pos);
        if x != y {
            fail(pos, &format!("AssertionError: lists differ at index {i}: {x} != {y} (lengths {n} and {m})"));
        }
    }
    if n != m {
        fail(pos, &format!("AssertionError: lists differ at index {} (lengths {n} and {m})", n.min(m)));
    }
}
