// Default stderr logging for the explicitly declared, bounded logger subset.
// All logger names are independent children of an unconfigured root. This
// private registry models getLogger identity without changing process settings.
use super::py_rt::{fail, Pos};
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::io::{self, Write};
use std::rc::Rc;

const MAX_LOGGERS: usize = 256;
const MAX_HANDLERS: usize = 256;
const MAX_MESSAGE_BYTES: usize = 65_536;

#[derive(Clone)]
pub struct Handler(Rc<()>);
impl Handler {
    pub fn new() -> Self { Self(Rc::new(())) }
}

#[derive(Clone)]
pub struct Logger(Rc<RefCell<Vec<Handler>>>);
thread_local! {
    static REGISTRY: RefCell<BTreeMap<String, Logger>> = RefCell::new(BTreeMap::new());
}

fn valid_name(name: &str) -> bool {
    !name.is_empty() && name.len() <= 64 && name != "root" &&
        name.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-'))
}

impl Logger {
    pub fn get(name: &str, pos: Pos) -> Self {
        if !valid_name(name) {
            fail(pos, "logging requires a literal ASCII non-root name of 1..64 bytes without dots");
        }
        REGISTRY.with(|registry| {
            let mut registry = registry.borrow_mut();
            if let Some(logger) = registry.get(name) { return logger.clone(); }
            if registry.len() >= MAX_LOGGERS {
                fail(pos, "logging subset supports at most 256 distinct logger names");
            }
            let logger = Self(Rc::new(RefCell::new(Vec::new())));
            registry.insert(name.to_owned(), logger.clone());
            logger
        })
    }

    pub fn add_handler(&self, handler: Handler, pos: Pos) {
        let mut handlers = self.0.borrow_mut();
        if handlers.iter().any(|h| Rc::ptr_eq(&h.0, &handler.0)) { return; }
        if handlers.len() >= MAX_HANDLERS {
            fail(pos, "logging subset supports at most 256 distinct handlers per logger");
        }
        handlers.push(handler);
    }

    pub fn warning(&self, msg: &str, pos: Pos) {
        if msg.len() > MAX_MESSAGE_BYTES {
            fail(pos, "logging warning exceeds 65536 UTF-8 bytes");
        }
        // Default StreamHandler formatter and WARNING lastResort both write
        // the unchanged string plus one newline. Identity-deduplicated
        // handlers each receive the same record; no root handlers exist.
        let count = self.0.borrow().len().max(1);
        let result = {
            let mut stderr = io::stderr().lock();
            (0..count).try_for_each(|_| -> io::Result<()> {
                stderr.write_all(msg.as_bytes())?;
                stderr.write_all(b"\n")?;
                stderr.flush()
            })
        };
        if result.is_err() { fail(pos, "logging subset requires writable stderr"); }
    }
}
