// Typed metadata is extracted from the source AST, not from executing Python.
// This formatter represents only required positional parameters and builtin
// annotations. The input is checked during translation; no dynamic reflection.
#[derive(Clone, Copy)]
pub enum Annotation {
    Int, Float, Complex, Bool, Str, Bytes, None,
}
impl Annotation {
    fn text(self) -> &'static str {
        match self {
            Self::Int => "int", Self::Float => "float",
            Self::Complex => "complex", Self::Bool => "bool",
            Self::Str => "str", Self::Bytes => "bytes", Self::None => "None",
        }
    }
}

pub fn format_signature(params: &[(&str, Annotation)], posonly: usize, result: Annotation) -> String {
    debug_assert!(posonly <= params.len());
    let mut text = String::from("(");
    for (i, (name, annotation)) in params.iter().enumerate() {
        if i != 0 { text.push_str(", "); }
        if i != 0 && i == posonly { text.push_str("/, "); }
        text.push_str(name);
        text.push_str(": ");
        text.push_str(annotation.text());
    }
    if posonly != 0 && posonly == params.len() { text.push_str(", /"); }
    text.push_str(") -> ");
    text.push_str(result.text());
    text
}
