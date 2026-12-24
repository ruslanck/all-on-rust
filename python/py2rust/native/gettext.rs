// NullTranslations without a catalog or fallback. Owned Rust strings;
// arguments are evaluated once, left-to-right, before selecting either form.
pub fn gettext(message: String) -> String {
    message
}

pub fn ngettext(singular: String, plural: String, n: i128) -> String {
    if n == 1 { singular } else { plural }
}
