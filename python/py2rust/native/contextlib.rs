// CPython nullcontext enters with the supplied object and exits without
// changing it, suppressing exceptions or managing external resources.
// In a direct single-item with statement the native block supplies the
// lexical control flow; this identity function moves the typed value.
pub fn enter<T>(value: T) -> T {
    value
}
