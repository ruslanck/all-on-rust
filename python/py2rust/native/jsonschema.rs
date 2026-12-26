// Local Draft 2020-12 type/required validator for one bounded flat instance.
// The native validator evaluates the predicates, with no external references.
#[allow(dead_code)]
pub enum Scalar<'a> {
    Null,
    Bool(bool),
    Int(i128),
    Float(f64),
    Text(&'a str),
}
pub enum Instance<'a> {
    Scalar(Scalar<'a>),
    Array(&'a [Scalar<'a>]),
    Object(&'a [(&'a str, Scalar<'a>)]),
}

pub fn is_valid(kind: Option<&str>, required: &[&str], instance: Instance<'_>) -> bool {
    let type_ok = match (kind, &instance) {
        (None, _) => true,
        (Some("null"), Instance::Scalar(Scalar::Null)) => true,
        (Some("boolean"), Instance::Scalar(Scalar::Bool(_))) => true,
        (Some("integer" | "number"), Instance::Scalar(Scalar::Int(_))) => true,
        (Some("integer"), Instance::Scalar(Scalar::Float(f))) => f.is_finite() && f.fract() == 0.0,
        (Some("number"), Instance::Scalar(Scalar::Float(f))) => f.is_finite(),
        (Some("string"), Instance::Scalar(Scalar::Text(_))) => true,
        (Some("array"), Instance::Array(_items)) => true,
        (Some("object"), Instance::Object(_)) => true,
        _ => false,
    };
    if !type_ok { return false; }
    match instance {
        Instance::Object(fields) => required.iter().all(|key| fields.iter().any(|(name, _)| name == key)),
        _ => true, // required is inapplicable to non-objects, not a type constraint.
    }
}
