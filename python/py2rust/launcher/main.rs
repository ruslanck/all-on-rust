#![cfg_attr(windows, windows_subsystem = "windows")]

mod pipeline;
#[cfg(windows)]
mod gui;

#[cfg(windows)]
fn main() {
    use std::io::Write;
    use std::sync::atomic::AtomicBool;
    let mut args=std::env::args_os().skip(1);
    let verb=args.next();
    if verb.is_none() {
        gui::run();
        return;
    }
    let bundle=match pipeline::Bundle::installed() {
        Ok(v)=>v, Err(e)=>{eprintln!("Py2Rust: {e}"); std::process::exit(1);}
    };
    let command=verb.unwrap();
    let outcome=if command=="--self-test" && args.next().is_none() {
        pipeline::self_test(&bundle)
    } else if command=="--run-file" {
        match args.next() {
            Some(path)=>pipeline::run_file(&bundle, &std::path::PathBuf::from(path),
                &args.collect::<Vec<_>>(),&AtomicBool::new(false), |_| {}),
            None=>{eprintln!("expected --run-file <file.py> [args...]");std::process::exit(2);}
        }
    } else if command=="--export-svg" {
        match (args.next(),args.next(),args.next()) {
            (Some(source),Some(destination),None)=>pipeline::export_svg(&bundle,
                &std::path::PathBuf::from(source),&std::path::PathBuf::from(destination),&AtomicBool::new(false)),
            _=>{eprintln!("expected --export-svg <file.py> <new-file.svg>");std::process::exit(2);}
        }
    } else {
        eprintln!("expected --self-test, --run-file <file.py> [args...] or --export-svg <file.py> <new-file.svg>");
        std::process::exit(2);
    };
    let _=std::io::stdout().write_all(&outcome.stdout);
    let _=std::io::stderr().write_all(&outcome.stderr);
    std::process::exit(outcome.code);
}
#[cfg(not(windows))]
fn main() { eprintln!("The launcher GUI targets Windows."); }
