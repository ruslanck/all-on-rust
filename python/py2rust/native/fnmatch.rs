// Compiled shell-style predicates, with no case folding or filesystem semantics.
// Tokens are validated by the translator; the pattern is bounded to 1024 scalars.
#[derive(Clone, Copy)]
pub enum Atom {
    Literal(u32),
    Any,
    Star,
    Class(u128),
}

pub fn fnmatchcase(name: &str, pattern: &[Atom]) -> bool {
    // row[j]: the first j tokens matched the whole consumed prefix.
    let mut row = vec![false; pattern.len() + 1];
    row[0] = true;
    for (j, token) in pattern.iter().enumerate() {
        row[j + 1] = row[j] && matches!(token, Atom::Star);
    }
    for scalar in name.chars().map(u32::from) {
        let mut diagonal = row[0];
        row[0] = false;
        for (j, &token) in pattern.iter().enumerate() {
            let old = row[j + 1];
            row[j + 1] = match token {
                Atom::Star       => old || row[j], // extend or match no characters
                Atom::Any        => diagonal,
                Atom::Literal(c) => diagonal && c == scalar,
                Atom::Class(m)   => diagonal && scalar < 128 && (m & (1u128 << scalar)) != 0,
            };
            diagonal = old;
        }
    }
    row[pattern.len()]
}
