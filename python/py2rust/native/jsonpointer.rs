// Bounded RFC 6901 traversal over a fixed literal JSON tree.
// The translator embeds only shape/type metadata and literal dictionary repr
// for the reference's verbose errors; Rust performs the actual traversal.
use crate::py_rt::{fail, Pos};

#[derive(Clone, Copy)]
pub enum Node<'a> {
    Null,
    Bool(bool),
    Int(i128),
    Float(f64),
    Text(&'a str),
    Array(&'a [Node<'a>]),
    Object(&'a [(&'a str, Node<'a>)], &'a str),
}
impl<'a> Node<'a> {
    pub fn null_value(self) { assert!(matches!(self, Node::Null)); }
    pub fn bool_value(self) -> bool { match self { Node::Bool(v) => v, _ => unreachable!("checked JSON bool") } }
    pub fn int_value(self) -> i128 { match self { Node::Int(v) => v, _ => unreachable!("checked JSON integer") } }
    pub fn float_value(self) -> f64 { match self { Node::Float(v) => v, _ => unreachable!("checked JSON float") } }
    pub fn str_value(self) -> String { match self { Node::Text(v) => v.to_owned(), _ => unreachable!("checked JSON str") } }
    pub fn len(self) -> i128 {
        match self { Node::Array(v) => v.len() as i128, Node::Object(v, _) => v.len() as i128, _ => unreachable!("checked container") }
    }
    pub fn at(self, idx: i128) -> Node<'a> {
        match self {
            Node::Array(v) => v[(if idx < 0 { v.len() as i128 + idx } else { idx }) as usize],
            _ => unreachable!("checked array"),
        }
    }
    pub fn field(self, key: &str) -> Node<'a> {
        match self {
            Node::Object(v, _) => v.iter().find(|(k,_)| *k == key).expect("checked field").1,
            _ => unreachable!("checked object"),
        }
    }
    pub fn unreachable_value(self) { unreachable!("checked invalid pointer must fail before returning"); }
}
fn error(pos:Pos, msg:&str) -> ! { fail(pos, &format!("JsonPointerException: {msg}")) }
fn validate_escapes(pointer:&str, pos:Pos) {
    let mut chars=pointer.chars();
    while let Some(c)=chars.next() {
        if c=='~' {
            match chars.next() {
                Some('0'|'1') => (),
                Some(c) => error(pos,&format!("Found invalid escape ~{c}")),
                None => error(pos,"Found invalid escape ~"),
            }
        }
    }
}
fn unescape(raw:&str) -> String {
    let mut out=String::with_capacity(raw.len());
    let mut chars=raw.chars();
    while let Some(c)=chars.next() {
        out.push(if c=='~' { match chars.next().expect("checked escape") { '0'=>'~','1'=>'/',_=>unreachable!("checked escape") } } else { c });
    }
    out
}
pub fn resolve<'a>(mut doc:Node<'a>, pointer:&str, pos:Pos)->Node<'a> {
    if pointer.len()>4096 || pointer.bytes().filter(|&b| b==b'/').count()>64 {
        fail(pos,"jsonpointer path outside bounded literal domain");
    }
    validate_escapes(pointer,pos);
    if pointer.is_empty() { return doc; }
    let path=pointer.strip_prefix('/').unwrap_or_else(||error(pos,"Location must start with /"));
    for token in path.split('/') {
        let part=unescape(token);
        doc=match doc {
            Node::Object(fields,repr) => fields.iter().find(|(k,_)| *k==part.as_str()).map(|(_,v)|*v)
                .unwrap_or_else(||error(pos,&format!("member '{part}' not found in {repr}"))),
            Node::Array(items) => {
                if part=="-" { fail(pos,"jsonpointer EndOfList is outside checked domain"); }
                let index_valid=part=="0" || (part.as_bytes().first().is_some_and(|b| matches!(b,b'1'..=b'9')) && part.bytes().all(|b|b.is_ascii_digit()));
                if !index_valid { error(pos,&format!("'{part}' is not a valid sequence index")); }
                let index=part.parse::<usize>().ok();
                index.and_then(|i|items.get(i)).copied().unwrap_or_else(||error(pos,&format!("index '{part}' is out of bounds")))
            }
            Node::Text(_) => error(pos,&format!("Cannot apply token '{part}' to non-container type <class 'str'>")),
            other => {
                let name=match other { Node::Null=>"NoneType", Node::Bool(_)=>"bool", Node::Int(_)=>"int", Node::Float(_)=>"float",_=>unreachable!() };
                error(pos,&format!("Document '<class '{name}'>' does not support indexing, must be mapping/sequence or support __getitem__"))
            }
        };
    }
    doc
}
