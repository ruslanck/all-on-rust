// Independently authored bounded plain text table formatter.
// tabulate 0.10.0 is a reference-only oracle, not included Rust source/data.
use super::py_rt::{fail, Pos};

const MAX_ROWS: usize = 64;
const MAX_COLS: usize = 16;
const MAX_CELL_BYTES: usize = 128;

fn valid_cell(cell: &str) -> bool {
    let bytes = cell.as_bytes();
    !bytes.is_empty()
        && bytes.len() <= MAX_CELL_BYTES
        && bytes[0].is_ascii_alphabetic()
        && bytes[bytes.len()-1] != b' '
        && bytes.iter().all(|&b| (b' '..=b'~').contains(&b))
        && !["nan", "inf", "infinity"].iter().any(|special| cell.eq_ignore_ascii_case(special))
}

pub fn plain_table(rows: &[&[&str]]) -> Option<String> {
    if rows.is_empty() || rows.len() > MAX_ROWS { return None; }
    let columns = rows[0].len();
    if columns == 0 || columns > MAX_COLS { return None; }
    let mut widths = [0usize; MAX_COLS];
    for row in rows {
        if row.len() != columns { return None; }
        for (i, &cell) in row.iter().enumerate() {
            if !valid_cell(cell) { return None; }
            widths[i] = widths[i].max(cell.len());
        }
    }
    // Printable ASCII ensures bytes == display width. Bounds above cap the
    // table at 64*(16*128+30)+63 bytes. Last-column trailing padding is omitted.
    let max_line: usize = widths[..columns].iter().sum::<usize>() + 2*(columns-1);
    let mut out = String::with_capacity(rows.len()*max_line + rows.len()-1);
    for (r, row) in rows.iter().enumerate() {
        if r != 0 { out.push('\n'); }
        for (c, &cell) in row.iter().enumerate() {
            out.push_str(cell);
            if c+1 < columns {
                let spaces = widths[c]-cell.len()+2;
                out.extend(std::iter::repeat_n(' ',spaces));
            }
        }
    }
    Some(out)
}

pub fn plain(rows: &[&[&str]], pos: Pos) -> String {
    plain_table(rows).unwrap_or_else(|| fail(pos, "ValueError: outside supported tabulate plain ASCII text table subset"))
}
