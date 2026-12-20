// Only the single-scalar predicate. Rust str already excludes surrogates.
pub fn in_table_a1(value: &str, position: super::py_rt::Pos) -> bool {
    let mut chars = value.chars();
    let code = match (chars.next(), chars.next()) {
        (Some(c), None) => c as u32,
        _ => super::py_rt::fail(position, "TypeError: category() argument must be a unicode character, not str"),
    };
    // First interval whose end is at least code. Gaps are not members.
    let index = data::RANGES.partition_point(|&(_, end)| end < code);
    data::RANGES.get(index).is_some_and(|&(start, _)| start <= code)
}
