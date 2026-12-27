// Local Linux host verification for the exact shared pipeline; no claim that
// this executes Win32 GUI or Windows job objects. Windows acceptance is CI.
#![cfg(not(windows))]
mod pipeline;
use pipeline::{Bundle, Outcome};
use std::ffi::OsString;
use std::path::PathBuf;
use std::sync::{Arc,atomic::{AtomicBool, Ordering}};
use std::{fs,thread,time::{Duration,Instant,SystemTime,UNIX_EPOCH}};

fn path(key:&str)->PathBuf { PathBuf::from(std::env::var_os(key).unwrap_or_else(||panic!("missing {key}"))) }
fn ok(result:Outcome)->Outcome {
    assert!(result.success(), "code={} stdout={} stderr={}",result.code,
        String::from_utf8_lossy(&result.stdout),String::from_utf8_lossy(&result.stderr));
    result
}
#[test]
fn pipeline_real_compile_and_run() {
    let bundle=Bundle{
        python:path("AOR_TEST_PYTHON"), translator:path("AOR_TEST_TRANSLATOR"),
        rustc:path("AOR_TEST_RUSTC"), sysroot:None,linker:None,target:None,
    };
    let stamp=SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
    let root=std::env::temp_dir().join(format!("aor-launcher-tests-{}-{stamp}",std::process::id()));
    fs::create_dir(&root).unwrap();
    let jobs=root.join("jobs");fs::create_dir(&jobs).unwrap();
    std::env::set_var("TMPDIR",&jobs);
    struct Cleanup(PathBuf);
    impl Drop for Cleanup { fn drop(&mut self) {let _=fs::remove_dir_all(&self.0);} }
    let _cleanup=Cleanup(root.clone());
    let cancel=AtomicBool::new(false);
    assert_eq!(ok(pipeline::self_test(&bundle)).stdout,b"Py2Rust one-click SELF-TEST OK\n");
    let source=root.join("ast.py");
    let code="from inflect import engine as E\nimport sys\nprint(E().plural('mouse'))\nprint(sys.argv[1])\n";
    fs::write(&source,code).unwrap();
    let mut phases=Vec::new();
    let result=ok(pipeline::run_file(&bundle,&source,&[OsString::from("юникод с пробелами")],
        &cancel,|p|phases.push(p)));
    assert_eq!(result.stdout,"mice\nюникод с пробелами\n".as_bytes());
    assert!(result.svg.is_none(),"ordinary native output must not become an SVG export");
    assert_eq!(phases,["Перевод Python → Rust…","Компиляция Rust…","Запуск нативного Rust…"]);
    assert_eq!(fs::read_to_string(&source).unwrap(),code);
    let unknown=root.join("unknown.py");
    fs::write(&unknown,"open('MUST_NOT_EXIST','w')\n").unwrap();
    let mut phases=Vec::new();
    let denied=pipeline::run_file(&bundle,&unknown,&[],&cancel,|p|phases.push(p));
    assert!(!denied.success() && denied.stdout.is_empty());
    assert!(denied.svg.is_none());
    assert_eq!(phases.len(),1);
    assert!(String::from_utf8_lossy(&denied.stderr).contains("Translate"));
    assert!(!root.join("MUST_NOT_EXIST").exists());
    let runtime=root.join("runtime.py");
    fs::write(&runtime,"print('before')\nprint(1//0)\n").unwrap();
    let failed=pipeline::run_file(&bundle,&runtime,&[],&cancel,|_|{});
    assert!(!failed.success() && failed.stdout==b"before\n");
    assert!(String::from_utf8_lossy(&failed.stderr).contains("integer division by zero"));
    assert!(failed.svg.is_none());

    // Exactly the supported native matplotlib artifact, not general run files.
    let plot=root.join("график.py");
    let plot_code="import matplotlib.pyplot as plt\nplt.plot([0,1,2], [1,3,2])\nplt.savefig('out.svg')\n";
    fs::write(&plot,plot_code).unwrap();
    let source_side=root.join("out.svg");fs::write(&source_side,b"KEEP SOURCE DIRECTORY FILE").unwrap();
    let plotted=ok(pipeline::run_file(&bundle,&plot,&[],&cancel,|_|{}));
    assert!(plotted.stdout.is_empty());
    let svg=plotted.svg.expect("successful native plot should retain bounded SVG bytes");
    assert!(svg.bytes().starts_with(b"<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<svg "));
    assert!(svg.bytes().windows(b"<path id=\"data-line\"".len()).any(|x|x==b"<path id=\"data-line\""));
    assert!(svg.bytes().ends_with(b"</svg>\n"));
    assert_eq!(fs::read(&source_side).unwrap(),b"KEEP SOURCE DIRECTORY FILE");
    assert_eq!(fs::read_to_string(&plot).unwrap(),plot_code);
    let saved=root.join("сохранённый график.svg");
    svg.save_as(&saved).unwrap();
    assert_eq!(fs::read(&saved).unwrap(),svg.bytes());
    assert!(svg.save_as(&saved).is_err());
    assert_eq!(fs::read(&saved).unwrap(),svg.bytes());
    let bad_suffix=root.join("bad.txt");assert!(svg.save_as(&bad_suffix).is_err()&&!bad_suffix.exists());
    let dangling=root.join("dangling.svg");
    #[cfg(unix)] {
        use std::os::unix::fs::symlink;
        symlink(root.join("MISSING"),&dangling).unwrap();
        assert!(svg.save_as(&dangling).is_err());
        assert!(fs::symlink_metadata(&dangling).unwrap().file_type().is_symlink());
        let linked=root.join("linked.svg");symlink(&saved,&linked).unwrap();
        assert!(pipeline::capture_svg(&linked).is_err());
    }
    let oversize=root.join("oversize.svg");fs::write(&oversize,vec![b'x';64*1024+1]).unwrap();
    assert!(pipeline::capture_svg(&oversize).is_err());
    let malformed=root.join("malformed.svg");fs::write(&malformed,b"<svg></svg>").unwrap();
    assert!(pipeline::capture_svg(&malformed).is_err());
    let explicit=root.join("headless.svg");
    ok(pipeline::export_svg(&bundle,&plot,&explicit,&cancel));
    assert_eq!(fs::read(&explicit).unwrap(),svg.bytes());
    let plain=root.join("plain.py");fs::write(&plain,"print(1)\n").unwrap();
    let not_plot=root.join("not-plot.svg");
    let denied_export=pipeline::export_svg(&bundle,&plain,&not_plot,&cancel);
    assert!(!denied_export.success() && denied_export.svg.is_none() && !not_plot.exists());
    let plot_fail=root.join("plot-fail.py");fs::write(&plot_fail,format!("{plot_code}print(1//0)\n")).unwrap();
    let failed_plot=pipeline::run_file(&bundle,&plot_fail,&[],&cancel,|_|{});
    assert!(!failed_plot.success() && failed_plot.svg.is_none());
    let invalid=root.join("not.txt");fs::write(&invalid,"print(1)").unwrap();
    let rejected=pipeline::run_file(&bundle,&invalid,&[],&cancel,|_|{});
    assert!(!rejected.success() && rejected.stdout.is_empty());
    let too_large=root.join("big.py");fs::write(&too_large,vec![b'#';8*1024*1024+1]).unwrap();
    assert!(!pipeline::run_file(&bundle,&too_large,&[],&cancel,|_|{}).success());
    let loud=root.join("loud.py");
    fs::write(&loud,format!("for i in range(1200):\n    print({:?})\n","x".repeat(1024))).unwrap();
    let bounded=ok(pipeline::run_file(&bundle,&loud,&[],&cancel,|_|{}));
    assert!(bounded.stdout.len()<1024*1024+100);
    assert!(bounded.stdout.ends_with(b"[Py2Rust: output limited to 1 MiB per stream]\n"));
    let infinite=root.join("infinite.py");fs::write(&infinite,format!("{plot_code}while True:\n    pass\n")).unwrap();
    let flag=Arc::new(AtomicBool::new(false));
    let flag2=flag.clone();
    let started=Instant::now();
    let result=pipeline::run_file(&bundle,&infinite,&[],&flag,move|phase| {
        if phase=="Запуск нативного Rust…" {
            let f=flag2.clone();thread::spawn(move||{thread::sleep(Duration::from_millis(250));f.store(true,Ordering::Release);});
        }
    });
    assert!(!result.success() && started.elapsed()<Duration::from_secs(30));
    assert!(result.svg.is_none());
    assert!(String::from_utf8_lossy(&result.stderr).contains("cancelled"));
    let pre=AtomicBool::new(true);
    let precancelled=pipeline::run_file(&bundle,&source,&[],&pre,|_|{});
    assert!(!precancelled.success() && precancelled.svg.is_none());
    assert_eq!(fs::read_dir(&jobs).unwrap().count(),0,"job directories left behind");
    println!("Actual host Rust compile/run, self-test, Unicode args, source preservation, atomic source rejection, native failure, input/output bounds, cancellation, cleanup, bounded SVG capture and exclusive user-selected export verified.");
}
