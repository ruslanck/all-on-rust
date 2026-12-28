// Fixed root-file subset of the default fsspec memory filesystem, no host I/O.
use std::{cell::RefCell, collections::BTreeMap, rc::Rc};
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

#[derive(Clone, Default)]
pub struct MemoryFs(Rc<RefCell<BTreeMap<String, Bytes>>>);

fn key(path: &str, pos: Pos) -> String {
    let name = path.strip_prefix("memory://").unwrap_or(path).trim_matches('/');
    if path.len() > 256 || name.is_empty() || name.len() > 128 ||
        !name.as_bytes()[0].is_ascii_alphanumeric() ||
        !name.bytes().all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'-' | b'.')) {
        fail(pos, "ValueError: unsupported fsspec memory root-file path");
    }
    format!("/{name}")
}

impl MemoryFs {
    pub fn new() -> Self { Self::default() }

    pub fn pipe(&self, path: &str, data: &[u8], pos: Pos) {
        let path = key(path,pos);
        if data.len() > 4096 { fail(pos, "ValueError: fsspec payload limit exceeded"); }
        let mut files = self.0.borrow_mut();
        if files.len() == 16 && !files.contains_key(&path) {
            fail(pos, "ValueError: fsspec memory file count limit exceeded");
        }
        files.insert(path, Bytes::from_slice(data));
    }

    pub fn cat(&self, path: &str, pos: Pos) -> Bytes {
        let path = key(path,pos);
        self.0.borrow().get(&path).cloned().unwrap_or_else(||
            fail(pos,&format!("FileNotFoundError: {path}")))
    }
}
