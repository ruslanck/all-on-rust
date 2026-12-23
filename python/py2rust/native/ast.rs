// Immutable expression metadata emitted by the translation-time parser.
// No expression evaluation, parser, Python runtime, or filesystem access.
use std::collections::VecDeque;
use std::rc::Rc;
use std::fmt::Write;

#[derive(Clone)]
pub struct Node(Rc<Data>);

#[derive(Clone, Copy)]
pub struct Span(pub u32, pub u32, pub u32, pub u32);

pub enum Field {
    Node(Node),
    Identifier(&'static str),
    Integer(i128),
}

struct Data {
    name: &'static str,
    fields: Vec<(&'static str, Field)>,
    span: Option<Span>,
}

impl Node {
    pub fn new(name: &'static str, fields: Vec<(&'static str, Field)>, span: Option<Span>) -> Self {
        Self(Rc::new(Data { name, fields, span }))
    }

    fn write_dump(&self, out: &mut String, include_attributes: bool) {
        let data = &self.0;
        out.push_str(data.name);
        out.push('(');
        for (i, (name, value)) in data.fields.iter().enumerate() {
            if i != 0 { out.push_str(", "); }
            out.push_str(name);
            out.push('=');
            match value {
                Field::Node(node) => node.write_dump(out, include_attributes),
                Field::Identifier(id) => {
                    // ASCII Python identifiers contain no quotes or escapes.
                    out.push('\'');
                    out.push_str(id);
                    out.push('\'');
                }
                Field::Integer(n) => write!(out, "{n}").unwrap(),
            }
        }
        if include_attributes {
            if let Some(Span(line, col, end_line, end_col)) = data.span {
                if !data.fields.is_empty() { out.push_str(", "); }
                write!(out, "lineno={line}, col_offset={col}, end_lineno={end_line}, end_col_offset={end_col}").unwrap();
            }
        }
        out.push(')');
    }

    pub fn dump(&self, include_attributes: bool) -> String {
        let mut out = String::new();
        self.write_dump(&mut out, include_attributes);
        out
    }

    pub fn walk(&self) -> Walk {
        Walk { queue: VecDeque::from([self.clone()]) }
    }
}

pub struct Walk {
    queue: VecDeque<Node>,
}

impl Iterator for Walk {
    type Item = Node;
    fn next(&mut self) -> Option<Node> {
        let node = self.queue.pop_front()?;
        for (_, field) in &node.0.fields {
            if let Field::Node(child) = field {
                self.queue.push_back(child.clone());
            }
        }
        Some(node)
    }
}
