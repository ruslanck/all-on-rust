// Immutable integer metadata only. No enforcement of a constraint and no
// Python or Pydantic validation/runtime; negative MinLen is stored as supplied.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Constraint {
    Gt(i128),
    MinLen(i128),
}
impl Constraint {
    pub fn value(self) -> i128 {
        match self { Self::Gt(n) | Self::MinLen(n) => n }
    }
}
impl std::fmt::Display for Constraint {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gt(n) => write!(f, "Gt(gt={n})"),
            Self::MinLen(n) => write!(f, "MinLen(min_length={n})"),
        }
    }
}
