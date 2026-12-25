// Independent bounded eager grouping of integer sequences (boltons 26.2.0).
// A fresh list is allocated for every group before the user loop starts.
use super::py_rt::{fail, IntList, Pos};

const MAX_ITEMS: usize = 4096;

fn width(size: i128) -> Result<usize, &'static str> {
    if size <= 0 { return Err("ValueError: expected a positive integer chunk size"); }
    if size > MAX_ITEMS as i128 { return Err("boltons.chunked: size exceeds subset limit 4096"); }
    Ok(size as usize)
}

pub fn group_values(values: &[i128], size: i128) -> Result<Vec<IntList>, &'static str> {
    let n=width(size)?;
    if values.len() > MAX_ITEMS { return Err("boltons.chunked: source exceeds subset limit 4096"); }
    Ok(values.chunks(n).map(|part| IntList::new(part.to_vec())).collect())
}

pub fn chunked(source: IntList, size: i128, pos: Pos) -> std::vec::IntoIter<IntList> {
    // Python evaluates the two arguments before chunked consumes the source.
    // The source handle was obtained first; grouping now sees any mutation
    // performed by the size expression and captures a complete eager snapshot.
    width(size).unwrap_or_else(|msg| fail(pos,msg));
    let len=source.len();
    if len > MAX_ITEMS as i128 { fail(pos,"boltons.chunked: source exceeds subset limit 4096"); }
    let values=(0..len).map(|i| source.at(i,pos)).collect::<Vec<_>>();
    group_values(&values,size).unwrap_or_else(|msg| fail(pos,msg)).into_iter()
}
