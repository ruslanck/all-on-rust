// Ordered longest blocks for scalar strings, no isjunk function or popularity filter.
use std::collections::HashMap;

struct Region { a0: usize, a1: usize, b0: usize, b1: usize }

fn longest(a: &[char], positions: &HashMap<char, Vec<usize>>, r: &Region,
           ends: &mut [(usize, usize)]) -> (usize, usize, usize) {
    // At right position j keep (last row stamp, length of the common run ending
    // there). Descending j preserves the previous row's j-1 entry. A row stamp
    // rejects stale entries without clearing a row of b.len() cells at every i.
    // The full scratch array is allocated once, not once per candidate pair.
    ends[r.b0..r.b1].fill((0, 0));
    let mut best = (r.a0, r.b0, 0);
    let limit = (r.a1 - r.a0).min(r.b1 - r.b0);
    for i in r.a0..r.a1 {
        let Some(js) = positions.get(&a[i]) else { continue; };
        let lo = js.partition_point(|&j| j < r.b0);
        let hi = js.partition_point(|&j| j < r.b1);
        for &j in js[lo..hi].iter().rev() {
            let k = if j > r.b0 && ends[j - 1].0 == i { ends[j - 1].1 + 1 } else { 1 };
            ends[j] = (i + 1, k);
            // Equal-length matches rank by lowest start in a, then in b, even
            // though we visit b backwards to share a single working row.
            if k > best.2 || (k == best.2 && (i + 1 - k, j + 1 - k) < (best.0, best.1)) {
                best = (i + 1 - k, j + 1 - k, k);
            }
        }
        if best.2 == limit { break; }
    }
    best
}

pub fn ratio(left: String, right: String) -> f64 {
    if left == right { return 1.0; } // Includes the two-empty case.
    if left.is_empty() || right.is_empty() { return 0.0; }
    // A fully contained operand is already one maximum block. Do NOT trim
    // shared ends on arbitrary inputs: that can change ordered tie-breaking.
    let (short, long) = if left.len() <= right.len() { (&left, &right) } else { (&right, &left) };
    if long.contains(short.as_str()) {
        let k = short.chars().count();
        return 2.0 * k as f64 / (k + long.chars().count()) as f64;
    }
    let a: Vec<_> = left.chars().collect();
    let b: Vec<_> = right.chars().collect();
    let mut positions = HashMap::<char, Vec<usize>>::new();
    for (j, &ch) in b.iter().enumerate() { positions.entry(ch).or_default().push(j); }
    let mut work = vec![Region { a0: 0, a1: a.len(), b0: 0, b1: b.len() }];
    let mut ends = vec![(0, 0); b.len()];
    let mut matched = 0usize;
    while let Some(r) = work.pop() {
        let (i, j, k) = longest(&a, &positions, &r, &mut ends);
        if k == 0 { continue; }
        matched += k;
        if r.a0 < i && r.b0 < j { work.push(Region { a0: r.a0, a1: i, b0: r.b0, b1: j }); }
        if i + k < r.a1 && j + k < r.b1 {
            work.push(Region { a0: i + k, a1: r.a1, b0: j + k, b1: r.b1 });
        }
    }
    2.0 * matched as f64 / (a.len() + b.len()) as f64
}
