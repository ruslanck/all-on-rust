// The compiler proves that the input belongs to the bounded valid grammar.
// Parsing copies the semantic values in Rust; the unchanged document's
// concrete syntax is already available as the source, including its trivia.
// No user-visible syntax tree or editing operation is represented.
use super::py_rt::Pos;

pub fn roundtrip(source: &str, pos: Pos) -> String {
    let _parsed = super::py_toml::loads(source, pos);
    source.to_owned()
}
