// CPython 3.12.16 keyword.kwlist and keyword.softkwlist.
// Exact string membership only; no normalization or source evaluation.
pub fn iskeyword(s: &str) -> bool {
    matches!(
        s,
        "False" | "None" | "True" | "and" | "as" | "assert" | "async"
        | "await" | "break" | "class" | "continue" | "def" | "del" | "elif"
        | "else" | "except" | "finally" | "for" | "from" | "global" | "if"
        | "import" | "in" | "is" | "lambda" | "nonlocal" | "not" | "or"
        | "pass" | "raise" | "return" | "try" | "while" | "with" | "yield"
    )
}

pub fn issoftkeyword(s: &str) -> bool {
    matches!(s, "_" | "case" | "match" | "type")
}
