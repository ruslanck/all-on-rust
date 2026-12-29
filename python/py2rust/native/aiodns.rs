// Native local fixture transport only. No DNS, sockets, subprocess, or FFI.
use std::future::{ready, Ready, Future};
use std::net::Ipv4Addr;
use std::task::{Context, Poll, Wake, Waker};
use std::sync::Arc;

pub struct AResult { pub host: String, pub ttl: u32 }
pub struct FakeChannel { records: Option<Vec<AResult>>, queried: bool, cancelled: bool, closed: bool }
fn fail(message: &str, loc: (usize,usize)) -> ! { super::py_rt::fail(loc, message) }
fn valid_name(s: &str) -> bool {
    s.len() <= 253 && s.ends_with(".invalid") && s.split('.').all(|label|
        !label.is_empty() && label.len() <= 63 && label.as_bytes()[0].is_ascii_alphanumeric() &&
        label.as_bytes()[label.len()-1].is_ascii_alphanumeric() &&
        label.bytes().all(|c| c.is_ascii_alphanumeric() || c==b'-'))
}
impl FakeChannel {
    pub fn from_records(records: &[(&str,u64)], loc: (usize,usize)) -> Self {
        if records.is_empty() || records.len()>64 { fail("ValueError: aiodns fixture requires 1..64 A records",loc); }
        let values = records.iter().map(|(host,ttl)| {
            let ip = host.parse::<Ipv4Addr>().unwrap_or_else(|_|fail("ValueError: aiodns requires canonical IPv4",loc));
            if ip.to_string()!=*host {fail("ValueError: aiodns requires canonical IPv4",loc);}
            if *ttl>u32::MAX as u64 {fail("ValueError: aiodns TTL requires unsigned 32-bit integer",loc);}
            AResult{host:ip.to_string(),ttl:*ttl as u32}
        }).collect();
        Self{records:Some(values),queried:false,cancelled:false,closed:false}
    }
    pub fn query(&mut self, name: &str, loc: (usize,usize)) -> Ready<Vec<AResult>> {
        if !valid_name(name) {fail("ValueError: aiodns fixture hostname must be bounded and end in .invalid",loc);}
        if self.queried || self.closed || self.cancelled {fail("RuntimeError: aiodns fake channel accepts one query",loc);}
        self.queried=true;
        ready(self.records.take().expect("validated fake fixture"))
    }
    pub fn close(&mut self, loc:(usize,usize)) {
        if !self.queried || self.cancelled || self.closed {fail("RuntimeError: aiodns fake channel requires one query then close",loc);}
        self.cancelled=true;self.closed=true;
    }
    pub fn check(&self, loc:(usize,usize)) {
        if !(self.queried && self.cancelled && self.closed) {fail("RuntimeError: aiodns fake channel did not finish workflow",loc);}
    }
}
struct Noop;
impl Wake for Noop { fn wake(self: Arc<Self>) {} }
pub fn complete(future: Ready<Vec<AResult>>, loc:(usize,usize)) -> Vec<AResult> {
    let mut future=std::pin::pin!(future);
    let waker=Waker::from(Arc::new(Noop));
    match future.as_mut().poll(&mut Context::from_waker(&waker)) {
        Poll::Ready(value)=>value,
        Poll::Pending=>fail("RuntimeError: aiodns local fixture must be ready",loc),
    }
}
