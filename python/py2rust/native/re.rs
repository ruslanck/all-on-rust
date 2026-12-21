// Full-string recognition only; the translator validates patterns and emits
// ASCII masks. No engine dependency, recursion, backtracking or Match object.
#[derive(Clone, Copy)]
pub enum Repeat { One, Opt, Star, Plus }

pub fn fullmatch(atoms: &[(u128, Repeat)], text: &str) -> bool {
    if !text.is_ascii() { return false; }
    // dp[j] means atoms[..j] exactly matched the text prefix seen so far.
    let mut dp = vec![false; atoms.len() + 1];
    dp[0] = true;
    for (i, &(_, q)) in atoms.iter().enumerate() {
        dp[i + 1] = dp[i] && matches!(q, Repeat::Opt | Repeat::Star);
    }
    for ch in text.bytes() {
        let bit = 1u128 << ch;
        let mut old_left = dp[0];
        dp[0] = false;
        for (i, &(mask, q)) in atoms.iter().enumerate() {
            let old = dp[i + 1];
            let hit = mask & bit != 0;
            dp[i + 1] = match q {
                Repeat::One => old_left && hit,
                Repeat::Opt => dp[i] || (old_left && hit),
                Repeat::Star => dp[i] || (old && hit),
                Repeat::Plus => (old_left || old) && hit,
            };
            old_left = old;
        }
    }
    dp[atoms.len()]
}
