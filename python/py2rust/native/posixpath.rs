// Purely lexical POSIX joining and basename, matching CPython 3.12.16.
// Strings are Unicode scalar sequences; '/' is the only delimiter.
// This module deliberately does not call any filesystem or host path API.
pub fn join(args: &[&str]) -> String {
    // The converter admits one to eight arguments. Starting with the first
    // preserves its exact spelling, including repeated or trailing slashes.
    let mut result = args[0].to_owned();
    for &arg in &args[1..] {
        if arg.starts_with('/') {
            result.clear();
        } else if !result.is_empty() && !result.ends_with('/') {
            result.push('/');
        }
        result.push_str(arg);
    }
    result
}

pub fn basename(path: &str) -> String {
    // A trailing slash denotes an empty basename, unlike PurePosixPath.name.
    path.rsplit('/').next().unwrap_or("").to_owned()
}
