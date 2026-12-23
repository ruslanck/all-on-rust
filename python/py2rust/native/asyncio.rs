// Single-task, single-thread executor for statically generated coroutines.
// The only supported pending future explicitly wakes itself once.
use std::future::Future;
use std::pin::Pin;
use std::sync::{Arc, atomic::{AtomicBool, Ordering}};
use std::task::{Context, Poll, Wake, Waker};

struct ReadyFlag(AtomicBool);
impl Wake for ReadyFlag {
    fn wake(self: Arc<Self>) { self.0.store(true, Ordering::Relaxed); }
    fn wake_by_ref(self: &Arc<Self>) { self.0.store(true, Ordering::Relaxed); }
}

pub fn run<F: Future>(future: F) -> F::Output {
    let flag = Arc::new(ReadyFlag(AtomicBool::new(true)));
    let waker = Waker::from(flag.clone());
    let mut cx = Context::from_waker(&waker);
    let mut future = std::pin::pin!(future);
    loop {
        assert!(flag.0.swap(false, Ordering::Relaxed),
                "unsupported future: pending without self-wake");
        match future.as_mut().poll(&mut cx) {
            Poll::Ready(value) => return value,
            Poll::Pending => {}
        }
    }
}

pub struct SleepZero(bool);
impl Future for SleepZero {
    type Output = ();
    fn poll(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<()> {
        if self.0 { Poll::Ready(()) } else {
            self.0 = true;
            cx.waker().wake_by_ref();
            Poll::Pending
        }
    }
}
pub fn sleep_zero() -> SleepZero { SleepZero(false) }
