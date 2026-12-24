// Immutable fixed C locale projections, matching CPython 3.12.16 Linux
// LC_ALL=C and CHAR_MAX=127. No host environment or locale query.
use super::py_rt::IntList;

pub fn string(field: &str) -> String {
    match field {
        "decimal_point" => ".",
        "thousands_sep" | "int_curr_symbol" | "currency_symbol" | "mon_decimal_point"
        | "mon_thousands_sep" | "positive_sign" | "negative_sign" => "",
        _ => unreachable!("translator validates C locale string field"),
    }.to_owned()
}

pub fn integer(field: &str) -> i128 {
    match field {
        "int_frac_digits" | "frac_digits" | "p_cs_precedes" | "p_sep_by_space"
        | "n_cs_precedes" | "n_sep_by_space" | "p_sign_posn" | "n_sign_posn" => 127,
        _ => unreachable!("translator validates C locale integer field"),
    }
}

pub fn grouping(field: &str) -> IntList {
    match field {
        "grouping" | "mon_grouping" => IntList::new(Vec::new()),
        _ => unreachable!("translator validates C locale grouping field"),
    }
}
