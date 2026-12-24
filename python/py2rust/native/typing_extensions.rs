// Only the static list[int] origin and argument descriptors; no Python
// classes, generic alias allocation, arbitrary typing or reflection.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Descriptor { List, Int }

impl std::fmt::Display for Descriptor {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(match self {
            Self::List => "<class 'list'>",
            Self::Int => "<class 'int'>",
        })
    }
}
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Args;
impl Args {
    pub fn len(self) -> i128 { 1 }
    pub fn at(self, n: i128, pos: super::py_rt::Pos) -> Descriptor {
        if isize::try_from(n).is_err() {
            super::py_rt::fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        if n == 0 || n == -1 { Descriptor::Int }
        else { super::py_rt::fail(pos, "IndexError: tuple index out of range") }
    }
}
impl std::fmt::Display for Args {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("(<class 'int'>,)")
    }
}
