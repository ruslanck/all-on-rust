// Single required positional string with default argparse help, CPython 3.12.16.
// All schema names and options are checked at translation; runtime handles
// only the declared positional and default help. No arbitrary action callbacks.
use super::{py_rt::{fail, Pos}, py_sys};
use std::cell::RefCell;
use std::io::{self, Write};
use std::rc::Rc;

#[derive(Clone)]
pub struct Parser(Rc<RefCell<Schema>>);
struct Schema {
    prog: Option<String>,
    field: Option<String>,
}
#[derive(Clone, PartialEq, Eq)]
pub struct Namespace { name: String, value: String }

impl Namespace {
    pub fn field(&self, name: &str, pos: Pos) -> String {
        if self.name != name {
            fail(pos, &format!("AttributeError: 'Namespace' object has no attribute {}", py_sys::repr_arg(name)));
        }
        self.value.clone()
    }
    pub fn text(&self) -> String {
        format!("Namespace({}={})", self.name, py_sys::repr_arg(&self.value))
    }
}
impl Parser {
    pub fn new(prog: Option<&str>) -> Self {
        Self(Rc::new(RefCell::new(Schema { prog: prog.map(str::to_owned), field: None })))
    }
    pub fn add_argument(&self, field: &str, pos: Pos) {
        let mut schema = self.0.borrow_mut();
        if schema.field.is_some() {
            fail(pos, "argparse subset supports exactly one add_argument per parser");
        }
        schema.field = Some(field.to_owned());
    }
    pub fn parse_args(&self, pos: Pos) -> Namespace {
        let schema = self.0.borrow();
        let field = schema.field.as_deref().unwrap_or_else(||
            fail(pos, "argparse subset requires one add_argument before parse_args"));
        let args: Vec<String> = py_sys::argv(pos).cells().collect();
        // POSIX spelling is deliberate: this adapter targets Linux, not a
        // Windows UNC/drive or launcher interpretation of argv[0].
        let prog = schema.prog.as_deref().unwrap_or_else(|| args[0].rsplit('/').next().unwrap());
        if !valid_prog(prog) {
            fail(pos, "argparse requires a 1..24 ASCII program basename [A-Za-z0-9._-]");
        }
        match parse(prog, field, &args[1..]) {
            Outcome::Value(value) => Namespace { name: field.to_owned(), value },
            Outcome::Exit { code, text } => {
                if code == 0 { print!("{}", text); let _ = io::stdout().flush(); }
                else { eprint!("{}", text); let _ = io::stderr().flush(); }
                // Python flushes stdout even when terminating with SystemExit(2).
                let _ = io::stdout().flush();
                std::process::exit(code);
            }
        }
    }
}
fn valid_prog(s: &str) -> bool {
    (1..=24).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b,b'.'|b'_'|b'-'))
}
#[derive(Debug, PartialEq, Eq)]
pub(super) enum Outcome {
    Value(String),
    Exit { code: i32, text: String },
}
fn usage(prog: &str, field: &str) -> String { format!("usage: {prog} [-h] {field}\n") }
fn error(prog: &str, field: &str, reason: &str) -> Outcome {
    Outcome::Exit { code:2, text: format!("{}{prog}: error: {reason}\n", usage(prog,field)) }
}
fn help(prog: &str, field: &str) -> Outcome {
    // CPython's default max_help_position is 24; all usage and help lines
    // are short at 80 columns. The positionals also contribute to alignment.
    let spaces = (field.len()+4).clamp(14,24)-12;
    Outcome::Exit { code:0, text: format!("{}\npositional arguments:\n  {field}\n\noptions:\n  -h, --help{}show this help message and exit\n",usage(prog,field), " ".repeat(spaces)) }
}
fn ignored(prog: &str, field: &str, value: &str) -> Outcome {
    error(prog,field,&format!("argument -h/--help: ignored explicit argument {}",py_sys::repr_arg(value)))
}
fn decimal_number(s: &str) -> bool {
    let Some(rest) = s.strip_prefix('-') else {return false;};
    // Python re '$' matches immediately before one terminal newline.
    let rest = rest.strip_suffix('\n').unwrap_or(rest);
    let mut dot = false;
    let mut digits_since_dot = 0usize;
    for ch in rest.chars() {
        if ch == '.' && !dot { dot = true; digits_since_dot = 0; }
        else if is_decimal(ch) { digits_since_dot += 1; }
        else { return false; }
    }
    digits_since_dot != 0
}
// Unicode decimal-digit runs derived from CPython 3.12.16 UCD 15.0.0.
fn is_decimal(ch: char) -> bool {
    let n=ch as u32;
    DECIMAL_RANGES.binary_search_by(|&(lo,hi)| {
        if hi<n {std::cmp::Ordering::Less}
        else if lo>n {std::cmp::Ordering::Greater}
        else {std::cmp::Ordering::Equal}
    }).is_ok()
}
const DECIMAL_RANGES: &[(u32,u32)] = &[
    (0x30,0x39),
    (0x660,0x669),
    (0x6f0,0x6f9),
    (0x7c0,0x7c9),
    (0x966,0x96f),
    (0x9e6,0x9ef),
    (0xa66,0xa6f),
    (0xae6,0xaef),
    (0xb66,0xb6f),
    (0xbe6,0xbef),
    (0xc66,0xc6f),
    (0xce6,0xcef),
    (0xd66,0xd6f),
    (0xde6,0xdef),
    (0xe50,0xe59),
    (0xed0,0xed9),
    (0xf20,0xf29),
    (0x1040,0x1049),
    (0x1090,0x1099),
    (0x17e0,0x17e9),
    (0x1810,0x1819),
    (0x1946,0x194f),
    (0x19d0,0x19d9),
    (0x1a80,0x1a89),
    (0x1a90,0x1a99),
    (0x1b50,0x1b59),
    (0x1bb0,0x1bb9),
    (0x1c40,0x1c49),
    (0x1c50,0x1c59),
    (0xa620,0xa629),
    (0xa8d0,0xa8d9),
    (0xa900,0xa909),
    (0xa9d0,0xa9d9),
    (0xa9f0,0xa9f9),
    (0xaa50,0xaa59),
    (0xabf0,0xabf9),
    (0xff10,0xff19),
    (0x104a0,0x104a9),
    (0x10d30,0x10d39),
    (0x11066,0x1106f),
    (0x110f0,0x110f9),
    (0x11136,0x1113f),
    (0x111d0,0x111d9),
    (0x112f0,0x112f9),
    (0x11450,0x11459),
    (0x114d0,0x114d9),
    (0x11650,0x11659),
    (0x116c0,0x116c9),
    (0x11730,0x11739),
    (0x118e0,0x118e9),
    (0x11950,0x11959),
    (0x11c50,0x11c59),
    (0x11d50,0x11d59),
    (0x11da0,0x11da9),
    (0x11f50,0x11f59),
    (0x16a60,0x16a69),
    (0x16ac0,0x16ac9),
    (0x16b50,0x16b59),
    (0x1d7ce,0x1d7ff),
    (0x1e140,0x1e149),
    (0x1e2f0,0x1e2f9),
    (0x1e4f0,0x1e4f9),
    (0x1e950,0x1e959),
    (0x1fbf0,0x1fbf9),
];
enum Arg<'a> { Positional, Unknown, Help, Explicit(&'a str) }
fn classify(s: &str) -> Arg<'_> {
    if !s.starts_with('-') || s=="-" { return Arg::Positional; }
    if s.starts_with("--") {
        let (prefix, explicit) = s.split_once('=').map_or((s,None), |(a,b)|(a,Some(b)));
        if "--help".starts_with(prefix) {
            return explicit.map_or(Arg::Help,Arg::Explicit);
        }
    } else if let Some(tail) = s.strip_prefix("-h") {
        if let Some(value) = tail.strip_prefix('=') {return Arg::Explicit(value);}
        // A cluster of -h actions is consumed before invoking any help action.
        // An unknown trailing short option still leaves a help action, while an
        // explicit '=' or '-' attached to a recognized h is an ArgumentError.
        let tail = tail.trim_start_matches('h');
        if let Some(value) = tail.strip_prefix('=') { return Arg::Explicit(value); }
        if tail.starts_with('-') {return Arg::Explicit(tail);}
        return Arg::Help;
    }
    if s.contains(' ') || decimal_number(s) {Arg::Positional} else {Arg::Unknown}
}
pub(super) fn parse(prog: &str, field: &str, args: &[String]) -> Outcome {
    let mut value = None;
    let mut extras: Vec<&str> = Vec::new();
    let mut cursor=0;
    while cursor<args.len() {
        let arg=&args[cursor];
        if arg=="--" {
            // '--' is omitted only by a positional match of the pattern
            // (-* A -*); after a prior non-adjacent match, it is an extra.
            if value.is_none() && cursor+1 < args.len() {
                value=Some(args[cursor+1].clone());
                extras.extend(args[cursor+2..].iter().map(String::as_str));
            } else {
                extras.extend(args[cursor..].iter().map(String::as_str));
            }
            break;
        }
        match classify(arg) {
            Arg::Help => return help(prog,field),
            Arg::Explicit(v) => return ignored(prog,field,v),
            Arg::Unknown => extras.push(arg),
            Arg::Positional => {
                if value.is_none() {
                    value=Some(arg.clone());
                    // The marker immediately following this first positional
                    // is matched by its own trailing -*, not retained as extra.
                    if args.get(cursor+1).is_some_and(|a| a=="--") {
                        extras.extend(args[cursor+2..].iter().map(String::as_str));
                        break;
                    }
                } else {extras.push(arg);}
            }
        }
        cursor+=1;
    }
    if let Some(value)=value {
        if extras.is_empty() {Outcome::Value(value)}
        else {error(prog,field,&format!("unrecognized arguments: {}",extras.join(" ")))}
    } else { error(prog,field,&format!("the following arguments are required: {field}")) }
}
