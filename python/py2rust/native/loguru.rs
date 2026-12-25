// Independent bounded in-memory singleton logger subset. No real log I/O.
use super::{py_click::Stream, py_rt::{fail, Pos}};
use std::cell::RefCell;

const MAX_BYTES: usize = 65_536;
const MAX_STATIC_BYTES: usize = 4096;

#[derive(Clone, Copy)]
pub enum Layout { Message, Compact, Space, Pipe, Dash }

pub fn format_text(message: &str, layout: Layout) -> Option<String> {
    let prefix = match layout {
        Layout::Message => "",
        Layout::Compact => "INFO:",
        Layout::Space => "INFO: ",
        Layout::Pipe => "INFO | ",
        Layout::Dash => "INFO - ",
    };
    if message.len() > MAX_BYTES || prefix.len() + message.len() + 1 > MAX_BYTES {
        return None;
    }
    let mut out = String::with_capacity(prefix.len() + message.len() + 1);
    out.push_str(prefix);
    out.push_str(message);
    out.push('\n');
    Some(out)
}

pub fn interpolate(prefix: &str, value: &str, suffix: &str) -> Option<String> {
    if prefix.len() + suffix.len() > MAX_STATIC_BYTES || value.len() > MAX_BYTES
        || prefix.len() + value.len() + suffix.len() > MAX_BYTES {
        return None;
    }
    let mut out = String::with_capacity(prefix.len() + value.len() + suffix.len());
    out.push_str(prefix);
    out.push_str(value);
    out.push_str(suffix);
    Some(out)
}

struct State { removed_default: bool, sink: Option<(Stream, Layout)> }
thread_local! {
    static STATE: RefCell<State> = const { RefCell::new(State { removed_default: false, sink: None }) };
}

fn guard(pos: Pos) {
    if !cfg!(target_os = "linux") {
        fail(pos, "loguru subset verified for Linux only");
    }
    if std::env::vars_os().any(|(key, _)| key.to_string_lossy().starts_with("LOGURU_")) {
        fail(pos, "loguru subset requires no LOGURU_ environment overrides");
    }
}

pub fn remove(pos: Pos) {
    guard(pos);
    STATE.with(|slot| {
        *slot.borrow_mut() = State { removed_default: true, sink: None };
    });
}

pub fn add(stream: Stream, layout: Layout, pos: Pos) {
    guard(pos);
    STATE.with(|slot| {
        let mut state = slot.borrow_mut();
        if !state.removed_default {
            fail(pos, "loguru subset requires logger.remove() before add/info (default stderr handler unsupported)");
        }
        if state.sink.is_some() {
            fail(pos, "loguru subset supports only one active StringIO sink; use logger.remove()");
        }
        state.sink = Some((stream, layout));
    });
}

pub fn info(message: String, pos: Pos) {
    guard(pos);
    if message.len() > MAX_BYTES {
        fail(pos, "ValueError: outside supported loguru 65536-byte message subset");
    }
    STATE.with(|slot| {
        let state = slot.borrow();
        if !state.removed_default {
            fail(pos, "loguru subset requires logger.remove() before add/info (default stderr handler unsupported)");
        }
        if let Some((stream, layout)) = &state.sink {
            let formatted = format_text(&message, *layout)
                .unwrap_or_else(|| fail(pos, "ValueError: outside supported loguru 65536-byte record subset"));
            stream.append_raw_loguru(&formatted, pos);
        }
    });
}

pub fn info_interpolated(prefix: &str, value: String, suffix: &str, pos: Pos) {
    let message = interpolate(prefix, &value, suffix)
        .unwrap_or_else(|| fail(pos, "ValueError: outside supported loguru interpolation subset"));
    info(message, pos);
}
