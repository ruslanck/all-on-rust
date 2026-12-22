// Single-directory glob.iglob("*") subset. Only directory entry names are read;
// no path supplied by callers, no metadata queries, no traversal or file contents.
use super::py_rt::{fail, Pos};
use std::ffi::OsStr;
use std::fs;

fn hidden(name: &OsStr) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        // Python excludes dot-prefixed names even if subsequent bytes are invalid UTF-8.
        name.as_bytes().first() == Some(&b'.')
    }
    #[cfg(not(unix))]
    {
        name.to_string_lossy().starts_with('.')
    }
}

pub fn iglob(pos: Pos) -> std::vec::IntoIter<String> {
    let mut names = Vec::new();
    let mut total = 0usize;
    // CPython glob._iterdir catches OSError; retain names yielded before a read error.
    if let Ok(entries) = fs::read_dir(".") {
        for entry in entries {
            let Ok(entry) = entry else { break };
            let name = entry.file_name();
            if hidden(&name) { continue; }
            let name = name.into_string()
                .unwrap_or_else(|_| fail(pos, "glob.iglob requires Unicode scalar filenames"));
            total = total.saturating_add(name.len());
            if names.len() >= 4096 || total > 1_048_576 {
                fail(pos, "glob.iglob supports at most 4096 visible names and 1048576 UTF-8 bytes");
            }
            names.push(name);
        }
    }
    // CPython snapshots scandir names for this pattern before yielding. The
    // order is filesystem-dependent; neither implementation promises sorting.
    names.into_iter()
}
