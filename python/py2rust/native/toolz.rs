// Bounded toolz.partition_all 1.2.0 for owned inline integer sequences.
// Groups are immutable tuples, never aliased mutable integer lists.
use super::py_rt::{fail, Pos};
use std::{fmt, rc::Rc};

#[derive(Clone, PartialEq, Eq)]
pub struct Group(Rc<[i128]>);

impl Group {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        let i = if index < 0 { self.len() + index } else { index };
        if !(0..self.len()).contains(&i) { fail(pos, "IndexError: tuple index out of range"); }
        self.0[i as usize]
    }
    pub fn cells(&self) -> impl Iterator<Item = i128> { self.0.to_vec().into_iter() }
}

impl fmt::Display for Group {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("(")?;
        for (i, value) in self.0.iter().enumerate() {
            if i != 0 { f.write_str(", ")?; }
            write!(f, "{value}")?;
        }
        if self.0.len() == 1 { f.write_str(",")?; }
        f.write_str(")")
    }
}

pub struct PartitionAll { values: std::vec::IntoIter<i128>, n: usize }

pub fn partition_all(n: i128, values: Vec<i128>, pos: Pos) -> PartitionAll {
    if isize::try_from(n).is_err() {
        fail(pos, "OverflowError: cannot fit 'int' into an index-sized integer");
    }
    if n > 4096 { fail(pos, "toolz.partition_all: size exceeds subset limit 4096"); }
    PartitionAll { values: values.into_iter(), n: n.max(0) as usize }
}

impl Iterator for PartitionAll {
    type Item = Group;
    fn next(&mut self) -> Option<Group> {
        if self.n == 0 || self.values.len() == 0 { return None; }
        let group: Vec<i128> = self.values.by_ref().take(self.n).collect();
        Some(Group(group.into()))
    }
}
