// Shared GUI/headless compiler pipeline. Only the pinned bundled translator
// is executed with Python. The selected .py file is data, never a command.
use std::ffi::{OsStr, OsString};
use std::fs::{self, File, Metadata, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const SOURCE_LIMIT: u64 = 8 * 1024 * 1024;
const CAPTURE_LIMIT: usize = 1024 * 1024;
// The supported matplotlib backend emits a small fixed-format SVG with at
// most 127 points. Never keep an arbitrary run-directory file or a large blob.
const SVG_LIMIT: u64 = 64 * 1024;
const MARKER_SCAN_LIMIT: u64 = 64 * 1024 * 1024;
static SERIAL: AtomicU64 = AtomicU64::new(0);

#[derive(Clone)]
pub struct Bundle {
    pub python: PathBuf,
    pub translator: PathBuf,
    pub rustc: PathBuf,
    pub sysroot: Option<PathBuf>,
    pub linker: Option<PathBuf>,
    pub target: Option<&'static str>,
}

impl Bundle {
    #[cfg(windows)]
    pub fn installed() -> io::Result<Self> {
        let exe = std::env::current_exe()?;
        let root = exe.parent().ok_or_else(|| io::Error::other("missing install directory"))?.to_path_buf();
        let sysroot = root.join("rust");
        let target = "x86_64-pc-windows-gnu";
        let linker = sysroot.join("lib").join("rustlib").join(target).join("bin")
            .join("self-contained").join("x86_64-w64-mingw32-gcc.exe");
        let bundle = Self {
            python: root.join("python").join("python.exe"),
            translator: root.join("engine").join("py2rust.py"),
            rustc: sysroot.join("bin").join("rustc.exe"),
            sysroot: Some(sysroot), linker: Some(linker), target: Some(target),
        };
        bundle.verify()?;
        Ok(bundle)
    }

    fn verify(&self) -> io::Result<()> {
        for p in [&self.python, &self.translator, &self.rustc] {
            if !p.is_file() {
                return Err(io::Error::new(io::ErrorKind::NotFound, format!("missing bundled file: {}", p.display())));
            }
        }
        if let Some(p) = &self.linker {
            if !p.is_file() { return Err(io::Error::new(io::ErrorKind::NotFound, format!("missing bundled linker: {}", p.display()))); }
        }
        let engine = self.translator.parent().ok_or_else(|| io::Error::other("missing engine directory"))?;
        if !engine.join("runtime.rs").is_file() || !engine.join("native").is_dir() {
            return Err(io::Error::new(io::ErrorKind::NotFound, "missing bundled Rust runtime"));
        }
        Ok(())
    }
}

struct TempJob { root: PathBuf }
impl TempJob {
    fn new() -> io::Result<Self> {
        let parent = std::env::temp_dir();
        let stamp = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
        for _ in 0..128 {
            let n = SERIAL.fetch_add(1, Ordering::Relaxed);
            let root = parent.join(format!("aor-py2rust-{}-{stamp:x}-{n:x}", std::process::id()));
            match fs::create_dir(&root) {
                Ok(()) => return Ok(Self { root }),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            }
        }
        Err(io::Error::other("could not create private compilation directory"))
    }
}
impl Drop for TempJob {
    fn drop(&mut self) {
        // Only a directory newly created by this process, never an input or
        // installed path. std remove_dir_all does not follow directory symlinks.
        if fs::symlink_metadata(&self.root).is_ok_and(|m| m.is_dir() && !m.file_type().is_symlink()) {
            let _ = fs::remove_dir_all(&self.root);
        }
    }
}

#[derive(Default)]
pub struct Outcome {
    pub code: i32,
    pub stdout: Vec<u8>,
    pub stderr: Vec<u8>,
    pub svg: Option<SvgExport>,
}
impl Outcome {
    fn fail(stage: &str, msg: impl std::fmt::Display) -> Self {
        Self { code: 1, stderr: format!("{stage}: {msg}\n").into_bytes(), stdout: Vec::new(), svg: None }
    }
    pub fn success(&self) -> bool { self.code == 0 }
}

// Bytes from one successful native run only. The temporary job can be
// removed before the user chooses a destination; no temporary path is kept.
pub struct SvgExport { bytes: Vec<u8> }
impl SvgExport {
    pub fn save_as(&self, destination: &Path) -> io::Result<()> {
        let destination=std::path::absolute(destination)?;
        if !destination.extension().and_then(OsStr::to_str).is_some_and(|s|s.eq_ignore_ascii_case("svg")) {
            return Err(io::Error::other("choose a new .svg file"));
        }
        #[cfg(windows)]
        {
            use std::os::windows::ffi::OsStrExt;
            use std::path::{Component, Prefix};
            if !matches!(destination.components().next(),Some(Component::Prefix(p)) if matches!(p.kind(),Prefix::Disk(_)|Prefix::UNC(..)|Prefix::VerbatimDisk(_)|Prefix::VerbatimUNC(..))) {
                return Err(io::Error::other("choose a normal local or shared file path"));
            }
            let Some(name)=destination.file_name() else {return Err(io::Error::other("invalid SVG filename"));};
            let base=name.to_string_lossy().split('.').next().unwrap_or("").trim_end().to_ascii_uppercase();
            let reserved=matches!(base.as_str(),"CON"|"PRN"|"AUX"|"NUL"|"CONIN$"|"CONOUT$") ||
                ((base.starts_with("COM")||base.starts_with("LPT")) && matches!(base.get(3..),Some("0"|"1"|"2"|"3"|"4"|"5"|"6"|"7"|"8"|"9"|"¹"|"²"|"³")));
            if reserved || name.encode_wide().any(|c|c==b':' as u16) {
                return Err(io::Error::other("invalid SVG filename"));
            }
        }
        // Exclusive creation refuses existing names, including symlinks. No
        // silent overwrites, even if a destination appeared after the dialog.
        let mut file=OpenOptions::new().write(true).create_new(true).open(&destination)?;
        let written=(||->io::Result<()> {
            if !plain_regular(&file.metadata()?) {return Err(io::Error::other("destination is not a regular file"));}
            file.write_all(&self.bytes)?;
            file.sync_all()
        })();
        drop(file);
        if written.is_err() {let _=fs::remove_file(&destination);}
        written
    }
    #[cfg(test)]
    pub(crate) fn bytes(&self) -> &[u8] { &self.bytes }
}

fn plain_regular(metadata: &Metadata) -> bool {
    if !metadata.is_file() || metadata.file_type().is_symlink() {return false;}
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if metadata.file_attributes()&0x400!=0 {return false;} // FILE_ATTRIBUTE_REPARSE_POINT
    }
    true
}

pub(crate) fn capture_svg(path: &Path) -> io::Result<SvgExport> {
    let before=fs::symlink_metadata(path)?;
    if !plain_regular(&before) || !(1..=SVG_LIMIT).contains(&before.len()) {
        return Err(io::Error::other("expected a bounded regular native out.svg"));
    }
    let mut options=OpenOptions::new();options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.custom_flags(0x0020_0000); // FILE_FLAG_OPEN_REPARSE_POINT
    }
    #[cfg(target_os="linux")]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(0x20000); // O_NOFOLLOW
    }
    let file=options.open(path)?;
    let metadata=file.metadata()?;
    if !plain_regular(&metadata) || !(1..=SVG_LIMIT).contains(&metadata.len()) {
        return Err(io::Error::other("expected a bounded regular native out.svg"));
    }
    let mut bytes=Vec::new();file.take(SVG_LIMIT+1).read_to_end(&mut bytes)?;
    // This is a fixed signature check for the trusted native adapter, not an
    // SVG sanitizer. The application never interprets or renders the document.
    const HEADER:&[u8]=b"<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"460.8pt\" height=\"345.6pt\" viewBox=\"0 0 460.8 345.6\" version=\"1.1\">\n";
    const LINE:&[u8]=b"<path id=\"data-line\" d=\"";
    if bytes.len() as u64>SVG_LIMIT || !bytes.starts_with(HEADER) || !bytes.ends_with(b"</svg>\n")
        || !bytes.is_ascii() || bytes.contains(&0) || !bytes.windows(LINE.len()).any(|w|w==LINE) {
        return Err(io::Error::other("native out.svg does not match the bounded plot format"));
    }
    Ok(SvgExport{bytes})
}

fn has_matplotlib_module(path:&Path) -> io::Result<bool> {
    // The pinned translator emits the module declaration on its own line.
    // Scan fixed-size buffers; a string literal cannot impersonate a source
    // line, and a huge generated program cannot cause unbounded allocation.
    const MARKER:&[u8]=b"mod py_matplotlib {";
    let mut file=File::open(path)?.take(MARKER_SCAN_LIMIT);
    let mut buf=[0u8;8192];let mut len=0usize;let mut matches=true;
    loop {
        let n=file.read(&mut buf)?;
        if n==0 {return Ok(false);}
        for &c in &buf[..n] {
            if c==b'\n' {
                if matches && (len==MARKER.len() || len==MARKER.len()+1) {return Ok(true);}
                len=0;matches=true;
            } else {
                if len<MARKER.len() {matches&=c==MARKER[len];}
                else {matches&=len==MARKER.len() && c==b'\r';}
                len+=1;
            }
        }
    }
}

#[cfg(windows)]
mod process_tree {
    use super::*;
    use std::ffi::c_void;
    use std::os::windows::io::AsRawHandle;
    use std::ptr;
    type Handle = *mut c_void;
    #[repr(C)]
    struct BasicLimits {
        process_time: i64, job_time: i64, flags: u32,
        working_min: usize, working_max: usize, active_processes: u32,
        affinity: usize, priority: u32, scheduling: u32,
    }
    #[repr(C)]
    struct IoCounters { counts: [u64; 6] }
    #[repr(C)]
    struct ExtendedLimits {
        basic: BasicLimits, io: IoCounters,
        process_memory: usize, job_memory: usize, peak_process: usize, peak_job: usize,
    }
    #[link(name="kernel32")]
    extern "system" {
        fn CreateJobObjectW(attributes: *const c_void, name: *const u16) -> Handle;
        fn SetInformationJobObject(job: Handle, class: i32, info: *const c_void, bytes: u32) -> i32;
        fn AssignProcessToJobObject(job: Handle, process: Handle) -> i32;
        fn TerminateJobObject(job: Handle, exit_code: u32) -> i32;
        fn CloseHandle(handle: Handle) -> i32;
        fn GetWindowsDirectoryW(buffer: *mut u16, size: u32) -> u32;
    }
    pub struct Job(Handle);
    impl Job {
        pub fn new() -> io::Result<Self> {
            unsafe {
                let handle = CreateJobObjectW(ptr::null(), ptr::null());
                if handle.is_null() { return Err(io::Error::last_os_error()); }
                let mut limits: ExtendedLimits = std::mem::zeroed();
                limits.basic.flags = 0x2000; // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                if SetInformationJobObject(handle, 9, (&limits as *const ExtendedLimits).cast(),
                    std::mem::size_of::<ExtendedLimits>() as u32) == 0 {
                    let err = io::Error::last_os_error();
                    CloseHandle(handle);
                    return Err(err);
                }
                Ok(Self(handle))
            }
        }
        pub fn attach(&self, child: &Child) -> io::Result<()> {
            let ok = unsafe { AssignProcessToJobObject(self.0, child.as_raw_handle().cast()) };
            if ok == 0 { Err(io::Error::last_os_error()) } else { Ok(()) }
        }
        pub fn terminate(&self) { unsafe { TerminateJobObject(self.0, 1); } }
    }
    impl Drop for Job { fn drop(&mut self) { unsafe { CloseHandle(self.0); } } }
    pub fn windows_dir() -> io::Result<PathBuf> {
        use std::os::windows::ffi::OsStringExt;
        let mut buf = vec![0u16; 32768];
        let n = unsafe { GetWindowsDirectoryW(buf.as_mut_ptr(), buf.len() as u32) } as usize;
        if n == 0 || n >= buf.len() {
            return Err(io::Error::other("cannot determine Windows system directory"));
        }
        Ok(PathBuf::from(OsString::from_wide(&buf[..n])))
    }
}
#[cfg(not(windows))]
mod process_tree {
    use super::*;
    // Host-only synthetic tests use the real local compiler and known fixtures.
    // The distributed Windows launcher uses kill-on-close Windows job objects.
    pub struct Job;
    impl Job {
        pub fn new() -> io::Result<Self> { Ok(Self) }
        pub fn attach(&self, _: &Child) -> io::Result<()> { Ok(()) }
        pub fn terminate(&self) {}
    }
}

struct Captured {
    status: ExitStatus,
    stdout: Vec<u8>,
    stderr: Vec<u8>,
    interrupted: Option<&'static str>,
}

fn read_capped(mut reader: impl Read) -> io::Result<Vec<u8>> {
    let mut buffer = [0u8; 8192];
    let mut bytes = Vec::new();
    let mut truncated = false;
    loop {
        let n = reader.read(&mut buffer)?;
        if n == 0 { break; }
        let accepted = n.min(CAPTURE_LIMIT.saturating_sub(bytes.len()));
        bytes.extend_from_slice(&buffer[..accepted]);
        if accepted != n { truncated = true; }
    }
    if truncated { bytes.extend_from_slice(b"\n[Py2Rust: output limited to 1 MiB per stream]\n"); }
    Ok(bytes)
}

fn run_command(mut cmd: Command, timeout: Duration, cancel: &AtomicBool) -> io::Result<Captured> {
    if cancel.load(Ordering::Acquire) {
        return Err(io::Error::new(io::ErrorKind::Interrupted, "cancelled"));
    }
    cmd.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let job = process_tree::Job::new()?;
    let mut child = cmd.spawn()?;
    if let Err(e) = job.attach(&child) {
        // A very small process can finish before assignment. For a live,
        // uncontained child fail closed instead of leaving it running.
        match child.try_wait() {
            Ok(Some(_)) => {},
            _ => { let _ = child.kill(); let _ = child.wait(); return Err(e); },
        }
    }
    let out = child.stdout.take().ok_or_else(|| io::Error::other("no stdout pipe"))?;
    let err = child.stderr.take().ok_or_else(|| io::Error::other("no stderr pipe"))?;
    let out_reader = thread::spawn(move || read_capped(out));
    let err_reader = thread::spawn(move || read_capped(err));
    let started = Instant::now();
    let mut interrupted = None;
    let status = loop {
        match child.try_wait() {
            Ok(Some(s)) => break Ok(s),
            Ok(None) => {},
            Err(e) => { job.terminate(); let _ = child.kill(); let _ = child.wait(); break Err(e); }
        }
        if cancel.load(Ordering::Acquire) || started.elapsed() >= timeout {
            interrupted = Some(if cancel.load(Ordering::Acquire) { "cancelled" } else { "time limit exceeded" });
            job.terminate();
            let _ = child.kill();
            break child.wait();
        }
        thread::sleep(Duration::from_millis(25));
    };
    // Closing a Windows job terminates any remaining child processes of rustc
    // (e.g. the linker), before waiting for pipe EOF.
    drop(job);
    let stdout = out_reader.join().map_err(|_| io::Error::other("stdout reader failed"))??;
    let stderr = err_reader.join().map_err(|_| io::Error::other("stderr reader failed"))??;
    Ok(Captured { status: status?, stdout, stderr, interrupted })
}

fn configured_command(bundle: &Bundle, program: &Path, work: &Path, toolchain: bool) -> io::Result<Command> {
    let mut cmd = Command::new(program);
    cmd.current_dir(work);
    #[cfg(windows)]
    {
        // Child-local environment only. Do not execute arbitrary programs via
        // the user's PATH, PYTHONPATH, RUSTFLAGS or shell configuration.
        cmd.env_clear();
        let windows = process_tree::windows_dir()?;
        let mut paths = Vec::new();
        if toolchain {
            if let Some(linker) = &bundle.linker {
                if let Some(p) = linker.parent() { paths.push(p.to_path_buf()); }
            }
            if let Some(rustc) = bundle.rustc.parent() { paths.push(rustc.to_path_buf()); }
            if let Some(python) = bundle.python.parent() { paths.push(python.to_path_buf()); }
        }
        paths.push(windows.join("System32"));
        paths.push(windows.clone());
        cmd.env("SystemRoot", &windows).env("WINDIR", &windows)
            .env("PATH", std::env::join_paths(paths).map_err(io::Error::other)?)
            .env("TMP", work).env("TEMP", work).env("RUST_BACKTRACE", "0");
    }
    #[cfg(not(windows))]
    {
        // Local host verification only; system gcc linker needs host PATH.
        let _ = (bundle,toolchain);
        for key in ["PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "RUSTFLAGS", "RUSTC_WRAPPER"] { cmd.env_remove(key); }
        cmd.env("TMPDIR",work);
    }
    Ok(cmd)
}

fn diagnostics(stderr: &mut Vec<u8>, phase: &str, capture: &Captured, failed: bool) {
    if failed || !capture.stdout.is_empty() || !capture.stderr.is_empty() {
        stderr.extend_from_slice(format!("{phase}:{}\n", if failed { " failed" } else { "" }).as_bytes());
        stderr.extend_from_slice(&capture.stdout);
        stderr.extend_from_slice(&capture.stderr);
        if !stderr.ends_with(b"\n") { stderr.push(b'\n'); }
        if let Some(reason) = capture.interrupted { stderr.extend_from_slice(format!("{reason}\n").as_bytes()); }
    }
}

pub fn run_file(bundle: &Bundle, source: &Path, args: &[OsString], cancel: &AtomicBool,
                mut progress: impl FnMut(&'static str)) -> Outcome {
    let inner = || -> io::Result<(TempJob, PathBuf, PathBuf, PathBuf)> {
        bundle.verify()?;
        let absolute = std::path::absolute(source)?;
        if !absolute.extension().and_then(OsStr::to_str).is_some_and(|s| s.eq_ignore_ascii_case("py")) {
            return Err(io::Error::other("select a .py file"));
        }
        let file_name = absolute.file_name().ok_or_else(|| io::Error::other("missing source filename"))?;
        let file = File::open(&absolute)?;
        let metadata=file.metadata()?;
        if !metadata.is_file() || metadata.len() > SOURCE_LIMIT {
            return Err(io::Error::other("input must be a regular .py file not exceeding 8 MiB"));
        }
        let mut input=Vec::new();
        file.take(SOURCE_LIMIT+1).read_to_end(&mut input)?;
        if input.len() as u64 > SOURCE_LIMIT { return Err(io::Error::other("input exceeds 8 MiB")); }
        let job=TempJob::new()?;
        let input_dir=job.root.join("input");
        let work=job.root.join("run");
        fs::create_dir(&input_dir)?;
        fs::create_dir(&work)?;
        let snapshot=input_dir.join(file_name);
        let mut out=OpenOptions::new().write(true).create_new(true).open(&snapshot)?;
        out.write_all(&input)?;
        Ok((job, absolute, snapshot, work))
    };
    let (job, absolute, snapshot, work) = match inner() {
        Ok(v) => v, Err(e) => return Outcome::fail("Prepare",e),
    };
    if cancel.load(Ordering::Acquire) { return Outcome::fail("Prepare","cancelled"); }
    let generated = job.root.join("generated.rs");
    let executable = job.root.join(if cfg!(windows) { "program.exe" } else { "program" });
    let mut stderr=Vec::new();

    progress("Перевод Python → Rust…");
    let mut converter=match configured_command(bundle,&bundle.python,&work,true) {
        Ok(v)=>v, Err(e)=>return Outcome::fail("Translate",e),
    };
    converter.args(["-I","-S","-X","utf8"]).arg(&bundle.translator)
        .arg(&snapshot).arg("-o").arg(&generated);
    let translated=match run_command(converter,Duration::from_secs(60),cancel) {
        Ok(v)=>v, Err(e)=>return Outcome::fail("Translate",e),
    };
    let failed=!translated.status.success() || translated.interrupted.is_some() || !generated.is_file();
    diagnostics(&mut stderr,"Translate",&translated,failed);
    if failed { return Outcome { code:1, stdout:Vec::new(), stderr, svg:None }; }

    progress("Компиляция Rust…");
    let mut compiler=match configured_command(bundle,&bundle.rustc,&work,true) {
        Ok(v)=>v, Err(e)=>return Outcome::fail("Compile",e),
    };
    compiler.arg("--edition=2021");
    if let Some(root)=&bundle.sysroot { compiler.arg("--sysroot").arg(root); }
    if let Some(target)=bundle.target { compiler.arg("--target").arg(target); }
    if let Some(linker)=&bundle.linker {
        let mut option=OsString::from("linker=");
        option.push(linker.as_os_str());
        compiler.arg("-C").arg(option).args(["-C","link-self-contained=yes","-C","target-feature=+crt-static"]);
    }
    compiler.arg(&generated).arg("-o").arg(&executable);
    let compiled=match run_command(compiler,Duration::from_secs(180),cancel) {
        Ok(v)=>v, Err(e)=>return Outcome::fail("Compile",e),
    };
    let failed=!compiled.status.success() || compiled.interrupted.is_some() || !executable.is_file();
    diagnostics(&mut stderr,"Compile",&compiled,failed);
    if failed { return Outcome { code:1, stdout:Vec::new(), stderr, svg:None }; }

    progress("Запуск нативного Rust…");
    let mut program=match configured_command(bundle,&executable,&work,false) {
        Ok(v)=>v, Err(e)=>return Outcome::fail("Run",e),
    };
    // Py2Rust's sys.argv adapter explicitly treats the first native argument
    // as Python argv[0]. Always pass the original absolute selected path.
    program.arg(&absolute).args(args);
    let ran=match run_command(program,Duration::from_secs(60),cancel) {
        Ok(v)=>v, Err(e)=>return Outcome::fail("Run",e),
    };
    stderr.extend_from_slice(&ran.stderr);
    if let Some(reason)=ran.interrupted {
        if !stderr.is_empty() && !stderr.ends_with(b"\n") { stderr.push(b'\n'); }
        stderr.extend_from_slice(format!("Run: {reason}\n").as_bytes());
    }
    let mut code=if ran.interrupted.is_some() {1} else {ran.status.code().unwrap_or(1)};
    let mut svg=None;
    // Cancel can race successful process exit. Never retain an export from a
    // cancelled run, including cancellation while collecting artifact bytes.
    if code==0 && !cancel.load(Ordering::Acquire) {
        match has_matplotlib_module(&generated) {
            Ok(true)=>match capture_svg(&work.join("out.svg")) {
                Ok(artifact)=>svg=Some(artifact),
                Err(e)=>{code=1;stderr.extend_from_slice(format!("Export: {e}\n").as_bytes());},
            },
            Ok(false)=>{},
            Err(e)=>{code=1;stderr.extend_from_slice(format!("Export: {e}\n").as_bytes());},
        }
    }
    if cancel.load(Ordering::Acquire) {
        if ran.interrupted.is_none() {
            if !stderr.is_empty() && !stderr.ends_with(b"\n") {stderr.push(b'\n');}
            stderr.extend_from_slice(b"Run: cancelled\n");
        }
        code=1;svg=None;
    }
    Outcome { code, stdout:ran.stdout, stderr, svg }
}

// Explicit headless entry for Windows installer verification. The ordinary
// --run-file path never writes artifacts outside its temporary directory.
pub fn export_svg(bundle:&Bundle,source:&Path,destination:&Path,cancel:&AtomicBool)->Outcome {
    let mut result=run_file(bundle,source,&[],cancel, |_| {});
    if result.success() {
        let saved=match &result.svg {
            Some(svg) if !cancel.load(Ordering::Acquire)=>svg.save_as(destination),
            _=>Err(io::Error::other("no successful native matplotlib SVG to export")),
        };
        if let Err(e)=saved {
            result.code=1;
            if !result.stderr.is_empty() && !result.stderr.ends_with(b"\n") {result.stderr.push(b'\n');}
            result.stderr.extend_from_slice(format!("Export: {e}\n").as_bytes());
        }
    }
    result.svg=None;
    result
}

pub fn self_test(bundle: &Bundle) -> Outcome {
    let job=match TempJob::new() { Ok(v)=>v, Err(e)=>return Outcome::fail("Self-test",e) };
    let input=job.root.join("пример с пробелами.py");
    let fixture="import math\nimport sys\nimport inflect\nprint(math.floor(42.8))\nprint(inflect.engine().plural('child'))\nprint(sys.argv[1])\n";
    if let Err(e)=fs::write(&input,fixture) { return Outcome::fail("Self-test",e); }
    let cancel=AtomicBool::new(false);
    let good=run_file(bundle,&input,&[OsString::from("проверка")],&cancel, |_| {});
    if !good.success() || good.stdout != "42\nchildren\nпроверка\n".as_bytes() {
        return Outcome::fail("Self-test",format!("native output mismatch; status {}; stdout {:?}; stderr {}",good.code,
            String::from_utf8_lossy(&good.stdout),String::from_utf8_lossy(&good.stderr)));
    }
    let unsupported=job.root.join("unsupported.py");
    if let Err(e)=fs::write(&unsupported,"open('MUST_NOT_EXIST','w')\n") { return Outcome::fail("Self-test",e); }
    let rejected=run_file(bundle,&unsupported,&[],&cancel, |_| {});
    if rejected.success() || !rejected.stdout.is_empty() || !rejected.stderr.windows(5).any(|s|s==b"error") {
        return Outcome::fail("Self-test","unsupported source was not rejected by translator");
    }
    let plot=job.root.join("plot.py");
    if let Err(e)=fs::write(&plot,"import matplotlib.pyplot as plt\nplt.plot([0,1,2], [1,3,2])\nplt.savefig('out.svg')\n") {
        return Outcome::fail("Self-test",e);
    }
    let saved=run_file(bundle,&plot,&[],&cancel, |_| {});
    let Some(svg)=saved.svg.as_ref().filter(|_|saved.success()) else {
        return Outcome::fail("Self-test",format!("native plot export failed: {}",String::from_utf8_lossy(&saved.stderr)));
    };
    let destination=job.root.join("explicit.svg");
    if let Err(e)=svg.save_as(&destination) {return Outcome::fail("Self-test",e);}
    if fs::read(&destination).ok().as_deref()!=Some(svg.bytes.as_slice()) || svg.save_as(&destination).is_ok()
        || fs::read(&destination).ok().as_deref()!=Some(svg.bytes.as_slice()) || job.root.join("out.svg").exists() {
        return Outcome::fail("Self-test","SVG save or exclusive destination check failed");
    }
    Outcome { code:0, stdout:b"Py2Rust one-click SELF-TEST OK\n".to_vec(), stderr:good.stderr, svg:None }
}
