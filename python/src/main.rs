//! Keep the interpreter in this process: no CPython executable or subprocess is involved.
use std::process::ExitCode;

use rustpython::{InterpreterBuilder, InterpreterBuilderExt};

fn main() -> ExitCode {
    // The pinned VM supplies the parser, bytecode compiler, runtime and CLI. init_stdlib
    // registers native modules and, with freeze-stdlib, the embedded Python modules.
    let interpreter = InterpreterBuilder::new().init_stdlib();
    rustpython::run(interpreter)
}
