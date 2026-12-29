// Single-task local executor for the fixed AnyIO asyncio backend subset.
// Only generated pure coroutines and 1..16 SleepZero futures are supported.
use crate::py_rt::{fail, Pos};
use std::future::Future;
use std::pin::Pin;
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};
use std::task::{Context, Poll, Wake, Waker};
struct WakeFlag(AtomicBool);
impl Wake for WakeFlag {
    fn wake(self: Arc<Self>) { self.0.store(true, Ordering::Relaxed); }
    fn wake_by_ref(self: &Arc<Self>) { self.0.store(true, Ordering::Relaxed); }
}
pub fn run<F: Future>(future: F, pos: Pos) -> F::Output {
    let flag=Arc::new(WakeFlag(AtomicBool::new(true)));
    let waker=Waker::from(flag.clone());
    let mut cx=Context::from_waker(&waker);
    let mut future=std::pin::pin!(future);
    for _ in 0..17 {
        if !flag.0.swap(false,Ordering::Relaxed) {
            fail(pos,"AnyIO pending task did not self-wake");
        }
        if let Poll::Ready(value)=future.as_mut().poll(&mut cx) {
            return value;
        }
    }
    fail(pos,"AnyIO executor exceeds 16 checkpoints")
}
pub struct SleepZero(bool);
impl Future for SleepZero {
    type Output=();
    fn poll(mut self: Pin<&mut Self>, cx:&mut Context<'_>)->Poll<()> {
        if self.0 { Poll::Ready(()) } else {
            self.0=true;
            cx.waker().wake_by_ref();
            Poll::Pending
        }
    }
}
pub fn sleep_zero()->SleepZero { SleepZero(false) }
