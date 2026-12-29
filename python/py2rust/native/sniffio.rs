// Fixed local asyncio context for statically validated sniffio programs.
use crate::py_rt::{fail, Pos};
use std::cell::Cell;
use std::future::Future;
thread_local! { static ACTIVE: Cell<bool> = const { Cell::new(false) }; }
struct Guard;
impl Drop for Guard {
    fn drop(&mut self) { ACTIVE.with(|a| a.set(false)); }
}
pub fn run<F: Future>(future: F, pos: Pos) -> F::Output {
    if ACTIVE.with(|a| a.replace(true)) {
        fail(pos, "sniffio nested executor is unsupported");
    }
    let _guard = Guard;
    super::py_asyncio::run(future)
}
pub fn current(pos: Pos) -> String {
    if ACTIVE.with(|a| a.get()) {
        "asyncio".to_owned()
    } else {
        fail(pos, "AsyncLibraryNotFoundError: unknown async library, or not in async context")
    }
}
