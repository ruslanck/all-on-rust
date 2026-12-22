// Windows lexical path splitting, pinned to CPython 3.12.16.
// Keep the original spelling, including mixed separators, case, and NUL.
// No filesystem, host path API, or OS call is involved.

fn separator(b: u8) -> bool {
    b == b'/' || b == b'\\'
}

// Both slash spellings are accepted in an extended UNC prefix. Only
// ASCII letters can uppercase to U, N, or C in CPython's Unicode table.
fn extended_unc(bytes: &[u8]) -> bool {
    let prefix = b"\\\\?\\UNC\\";
    bytes.get(..prefix.len()).is_some_and(|s| {
        s.iter().zip(prefix).all(|(&actual, &expected)| {
            if expected == b'\\' {
                separator(actual)
            } else {
                actual.eq_ignore_ascii_case(&expected)
            }
        })
    })
}

fn next_separator(bytes: &[u8], start: usize) -> Option<usize> {
    bytes.get(start..)?.iter().position(|&b| separator(b)).map(|i| start + i)
}

fn drive_end(path: &str) -> usize {
    let bytes = path.as_bytes();
    if bytes.first().is_some_and(|&b| separator(b)) {
        if bytes.get(1).is_some_and(|&b| separator(b)) {
            // UNC/device drive: if either separator is missing, the entire
            // input is the drive. Repeated separators are not collapsed.
            let start = if extended_unc(bytes) { 8 } else { 2 };
            return next_separator(bytes, start)
                .and_then(|i| next_separator(bytes, i + 1))
                .unwrap_or(bytes.len());
        }
        // A rooted relative path has no drive.
        return 0;
    }
    // CPython tests the second Unicode character, not the second byte,
    // and does not require the first character to be a letter.
    match path.char_indices().nth(1) {
        Some((i, ':')) => i + 1,
        _ => 0,
    }
}

pub fn splitdrive(path: &str) -> (String, String) {
    // All possible split boundaries are ASCII delimiters or string ends,
    // including the colon following a multibyte scalar.
    let (drive, tail) = path.split_at(drive_end(path));
    (drive.to_owned(), tail.to_owned())
}

pub fn basename(path: &str) -> String {
    // The drive is excluded even when it contains separator characters.
    // A rooted path, bare drive, or trailing separator has an empty name.
    path[drive_end(path)..].rsplit(['/', '\\']).next().unwrap_or("").to_owned()
}
