// Bounded fixed-schema validation, independently implemented from the
// checked fastjsonschema 2.22.3 type/required behavior.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub enum Scalar<'a> {
    Null,
    Bool(bool),
    Int(i128),
    Float(f64),
    Text(&'a str),
}
impl Scalar<'_> {
    pub fn null_value(self) { assert!(matches!(self, Scalar::Null)); }
    pub fn bool_value(self) -> bool { match self { Scalar::Bool(v) => v, _ => unreachable!("checked bool") } }
    pub fn int_value(self) -> i128 { match self { Scalar::Int(v) => v, _ => unreachable!("checked integer") } }
    pub fn float_value(self) -> f64 { match self { Scalar::Float(v) => v, _ => unreachable!("checked float") } }
    pub fn str_value(self) -> String { match self { Scalar::Text(v) => v.to_owned(), _ => unreachable!("checked str") } }
}
pub enum Instance<'a> {
    Scalar(Scalar<'a>),
    Array(&'a [Scalar<'a>]),
    Object(&'a [(&'a str, Scalar<'a>)]),
}
impl<'a> Instance<'a> {
    pub fn scalar(self) -> Scalar<'a> {
        match self { Instance::Scalar(v) => v, _ => unreachable!("checked scalar") }
    }
    pub fn len(&self) -> i128 {
        match self {
            Instance::Array(items) => items.len() as i128,
            Instance::Object(fields) => fields.len() as i128,
            _ => unreachable!("checked container"),
        }
    }
    pub fn at(self, idx: i128) -> Scalar<'a> {
        match self {
            Instance::Array(items) => {
                let index = if idx < 0 { items.len() as i128 + idx } else { idx };
                items[index as usize]
            }
            _ => unreachable!("checked array"),
        }
    }
    pub fn field(self, key: &str) -> Scalar<'a> {
        match self {
            Instance::Object(fields) => fields.iter().find(|(k, _)| *k == key).expect("checked field").1,
            _ => unreachable!("checked object"),
        }
    }
}
pub fn validate<'a>(kind: Option<&str>, required: &[(&str, &str)], instance: Instance<'a>, pos: Pos) -> Instance<'a> {
    let type_ok = match (kind, &instance) {
        (None, _) => true,
        (Some("null"), Instance::Scalar(Scalar::Null)) => true,
        (Some("boolean"), Instance::Scalar(Scalar::Bool(_))) => true,
        (Some("integer" | "number"), Instance::Scalar(Scalar::Int(_))) => true,
        (Some("integer"), Instance::Scalar(Scalar::Float(f))) => f.is_finite() && f.fract() == 0.0,
        (Some("number"), Instance::Scalar(Scalar::Float(f))) => f.is_finite(),
        (Some("string"), Instance::Scalar(Scalar::Text(_))) => true,
        (Some("array"), Instance::Array(_)) => true,
        (Some("object"), Instance::Object(_)) => true,
        _ => false,
    };
    if !type_ok {
        fail(pos, &format!("JsonSchemaValueException: data must be {}", kind.expect("checked type")));
    }
    if let Instance::Object(fields) = &instance {
        // Python repr strings of the literal required keys are embedded
        // separately; native validation and Unicode sorting of missing keys
        // are performed here, so no result is precomputed by the translator.
        let mut missing: Vec<(&str, &str)> = required.iter().copied()
            .filter(|(key, _)| !fields.iter().any(|(name, _)| name == key)).collect();
        if !missing.is_empty() {
            missing.sort_unstable_by(|a, b| a.0.cmp(b.0));
            let list = missing.iter().map(|(_, repr)| *repr).collect::<Vec<_>>().join(", ");
            fail(pos, &format!("JsonSchemaValueException: data must contain [{list}] properties"));
        }
    }
    instance
}
