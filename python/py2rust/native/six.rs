// Independent bounded Python 3 dict item iteration. Keys retain original insertion
// order; a repeated key replaces its value, not its position.
use super::py_rt::{fail, Pos};
use std::collections::HashMap;
const CAP: usize = 4096;

pub fn ordered(pairs: Vec<(String, i128)>) -> Result<Vec<(String, i128)>, &'static str> {
    if pairs.len() > CAP { return Err("six.iteritems: pair count exceeds subset limit 4096"); }
    let mut positions: HashMap<String, usize> = HashMap::new();
    let mut entries: Vec<(String, i128)> = Vec::new();
    for (key, value) in pairs {
        if key.len() > CAP { return Err("six.iteritems: key exceeds 4096 UTF-8 bytes"); }
        if let Some(&index) = positions.get(&key) {
            entries[index].1 = value;
        } else {
            positions.insert(key.clone(), entries.len());
            entries.push((key,value));
        }
    }
    Ok(entries)
}

pub fn items(pairs: Vec<(String, i128)>, pos: Pos) -> std::vec::IntoIter<(String, i128)> {
    ordered(pairs).unwrap_or_else(|msg| fail(pos,msg)).into_iter()
}

pub fn items_literals(pairs: &[(&str, i128)], pos: Pos) -> std::vec::IntoIter<(String, i128)> {
    if pairs.len() > CAP { fail(pos,"six.iteritems: pair count exceeds subset limit 4096"); }
    items(pairs.iter().map(|(key,value)| (String::from(*key),*value)).collect(),pos)
}
