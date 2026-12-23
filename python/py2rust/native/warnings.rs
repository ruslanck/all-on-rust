// One UserWarning category, fresh process defaults, and one generated source
// module. Neither Python environment policy nor source text is read.
use super::py_rt::{fail, Pos};
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::io::{self, Write};

const MAX_MESSAGE_BYTES: usize = 65_536;
const MAX_REGISTRY_ENTRIES: usize = 4_096;

#[derive(Clone, Copy)]
pub enum Action { Default, Ignore, Always }

struct State {
    action: Action,
    seen: BTreeMap<usize, Vec<String>>,
    entries: usize,
}

thread_local! {
    static STATE: RefCell<State> = RefCell::new(State {
        action: Action::Default, seen: BTreeMap::new(), entries: 0,
    });
}

pub fn simplefilter(action: Action) {
    // CPython invalidates module warning registries on every filter mutation,
    // even if the new effective action is the same as the previous one.
    STATE.with(|slot| {
        let mut state = slot.borrow_mut();
        state.action = action;
        state.seen.clear();
        state.entries = 0;
    });
}

pub fn warn(msg: &str, pos: Pos) {
    if msg.len() > MAX_MESSAGE_BYTES {
        fail(pos, "warnings message exceeds 65536 UTF-8 bytes");
    }
    let display = STATE.with(|slot| {
        let mut state = slot.borrow_mut();
        match state.action {
            Action::Ignore => false,
            Action::Always => true,
            Action::Default => {
                if state.seen.get(&pos.0).is_some_and(|messages| messages.iter().any(|m| m == msg)) {
                    return false;
                }
                if state.entries >= MAX_REGISTRY_ENTRIES {
                    fail(pos, "warnings registry exceeds 4096 distinct message/line entries");
                }
                state.seen.entry(pos.0).or_default().push(msg.to_owned());
                state.entries += 1;
                true
            }
        }
    });
    if display {
        // Deliberate privacy/standalone difference: basename only, no source
        // snippets or access to the original Python file.
        let result = {
            let mut stderr = io::stderr().lock();
            write!(stderr, "{}:{}: UserWarning: {}\n", super::PY_SOURCE, pos.0, msg)
                .and_then(|_| stderr.flush())
        };
        if result.is_err() { fail(pos, "warnings subset requires writable stderr"); }
    }
}
