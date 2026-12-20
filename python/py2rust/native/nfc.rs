// UAX #15 canonical decomposition, stable ordering, and composition for the
// checked-in Unicode 15.0.0 database. This module is embedded only when used.
use self::data::{CANONICAL, CCC_RANGES, COMPOSITION};

const SBASE: u32 = 0xac00;
const LBASE: u32 = 0x1100;
const VBASE: u32 = 0x1161;
const TBASE: u32 = 0x11a7;
const LCOUNT: u32 = 19;
const VCOUNT: u32 = 21;
const TCOUNT: u32 = 28;
const NCOUNT: u32 = VCOUNT * TCOUNT;
const SCOUNT: u32 = LCOUNT * NCOUNT;

fn combining_class(cp: u32) -> u8 {
    let i = CCC_RANGES.partition_point(|&(_, end, _)| end < cp);
    match CCC_RANGES.get(i) {
        Some(&(start, _, class)) if start <= cp => class,
        _ => 0,
    }
}

fn decompose(cp: u32, dest: &mut Vec<(u32, u8)>) {
    if (SBASE..SBASE + SCOUNT).contains(&cp) {
        let i = cp - SBASE;
        dest.push((LBASE + i / NCOUNT, 0));
        dest.push((VBASE + (i % NCOUNT) / TCOUNT, 0));
        let t = i % TCOUNT;
        if t != 0 { dest.push((TBASE + t, 0)); }
    } else if let Ok(i) = CANONICAL.binary_search_by_key(&cp, |&(key, _, _)| key) {
        // Recursion follows the acyclic UCD mapping, never input nesting.
        let (_, first, second) = CANONICAL[i];
        decompose(first, dest);
        if second != 0 { decompose(second, dest); }
    } else {
        dest.push((cp, combining_class(cp)));
    }
}

fn compose(a: u32, b: u32) -> Option<u32> {
    if (LBASE..LBASE + LCOUNT).contains(&a) && (VBASE..VBASE + VCOUNT).contains(&b) {
        return Some(SBASE + (a - LBASE) * NCOUNT + (b - VBASE) * TCOUNT);
    }
    if (SBASE..SBASE + SCOUNT).contains(&a) && (a - SBASE) % TCOUNT == 0
            && b > TBASE && b < TBASE + TCOUNT {
        return Some(a + (b - TBASE));
    }
    COMPOSITION.binary_search_by_key(&(a, b), |&(left, right, _)| (left, right))
        .ok().map(|i| COMPOSITION[i].2)
}

pub fn normalize(text: String) -> String {
    if text.is_ascii() { return text; }
    let mut seq = Vec::new();
    for c in text.chars() { decompose(c as u32, &mut seq); }

    // Sort only marks between starters, stably: marks of equal class keep
    // input order. Leading non-starters obey the same ordering. Long runs
    // take O(n log n) time rather than shifting each mark past all its peers.
    let mut marks = 0;
    for i in 0..seq.len() {
        if seq[i].1 == 0 {
            seq[marks..i].sort_by_key(|&(_, ccc)| ccc);
            marks = i + 1;
        }
    }
    seq[marks..].sort_by_key(|&(_, ccc)| ccc);

    // Compact the ordered sequence in place. A successfully composed mark
    // does not block the next; an intervening mark of equal class does.
    let mut starter: Option<usize> = None;
    let mut last_class = 0;
    let mut written = 0;
    for i in 0..seq.len() {
        let (cp, ccc) = seq[i];
        if let Some(pos) = starter {
            if last_class == 0 || last_class < ccc {
                if let Some(combined) = compose(seq[pos].0, cp) {
                    seq[pos].0 = combined;
                    continue;
                }
            }
        }
        if ccc == 0 { starter = Some(written); }
        seq[written] = (cp, ccc);
        written += 1;
        last_class = ccc;
    }

    let mut result = String::with_capacity(text.len());
    for &(cp, _) in &seq[..written] {
        result.push(char::from_u32(cp).expect("UCD mappings contain Unicode scalars"));
    }
    result
}
