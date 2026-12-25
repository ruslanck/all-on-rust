// Independent bounded CLI dispatch for one required Typer string argument.
// This does not implement Rich help rendering, shell completion or callbacks as objects.
use super::{py_rt::{fail, Pos}, py_sys};

const MAX_BYTES: usize = 4096;

pub fn positional(args: &[String]) -> Option<String> {
    let value = match args {
        [v] if !v.starts_with('-') || v == "-" => v,
        [stop, v] if stop == "--" => v,
        _ => return None,
    };
    if value.len() > MAX_BYTES { return None; }
    Some(value.clone())
}

pub fn argument(pos: Pos) -> String {
    if !cfg!(target_os = "linux") {
        fail(pos, "Typer subset requires Linux startup argv; other platforms are unsupported");
    }
    let argv: Vec<String> = py_sys::argv(pos).cells().collect();
    let prog = argv[0].rsplit('/').next().unwrap();
    if !(1..=128).contains(&prog.len()) || !prog.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b,b'.'|b'_'|b'-')) {
        fail(pos, "Typer subset requires a 1..128-byte ASCII script basename [A-Za-z0-9._-]");
    }
    let complete = format!("_{}_COMPLETE", prog.replace('-', "_").to_ascii_uppercase());
    if std::env::var_os(complete).is_some_and(|s| !s.is_empty()) {
        fail(pos, "Typer subset does not support shell completion");
    }
    positional(&argv[1..]).unwrap_or_else(|| fail(pos, "Typer subset requires one positional str (0..4096 UTF-8 bytes), optionally preceded by --; options, help, missing and extra arguments are unsupported"))
}
