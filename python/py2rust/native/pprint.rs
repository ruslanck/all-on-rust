// CPython 3.12.16 pprint.pformat with default layout and flat exact i128s.
// Keep the shared list alive, but read it only after BOTH arguments have run.
pub fn pformat(value: super::py_rt::IntList, width: i128, pos: super::py_rt::Pos) -> String {
    if width == 0 {
        super::py_rt::fail(pos, "ValueError: width must be != 0");
    }
    let one_line = value.to_string();
    // Only ASCII decimal integers, ASCII punctuation, and spaces are possible.
    // The full length includes both brackets. Compare against signed i128
    // directly: negative widths are valid, and huge widths need no allocation.
    if one_line.len() as i128 <= width {
        one_line
    } else {
        // With indent=1 and compact=False CPython puts each subsequent
        // element on a new line. Empty lists and single integers don't split.
        one_line.replace(", ", ",\n ")
    }
}
