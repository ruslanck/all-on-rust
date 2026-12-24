// Deterministic first MT19937 result for an explicit bounded integer seed.
// Integer seeding and first 53-bit sample match CPython v3.12.16 _randommodule.c.
// No entropy or security use; no persistent generator state is exposed.
//
// Copyright (C) 1997 - 2002, Makoto Matsumoto and Takuji Nishimura,
// All rights reserved.
//
// Redistribution and use in source and binary forms, with or without
// modification, are permitted provided that the following conditions
// are met:
//
// 1. Redistributions of source code must retain the above copyright
//    notice, this list of conditions and the following disclaimer.
//
// 2. Redistributions in binary form must reproduce the above copyright
//    notice, this list of conditions and the following disclaimer in the
//    documentation and/or other materials provided with the distribution.
//
// 3. The names of its contributors may not be used to endorse or promote
//    products derived from this software without specific prior written
//    permission.
//
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
// "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
// LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
// A PARTICULAR PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL THE COPYRIGHT OWNER OR
// CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
// EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
// PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
// PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
// LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
// NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
// SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

use super::py_rt::{fail, Pos};

const N: usize = 624;
const M: usize = 397;

fn mix(previous: u32, factor: u32) -> u32 {
    (previous ^ (previous >> 30)).wrapping_mul(factor)
}

fn initial_state(seed: u128) -> [u32; N] {
    // CPython uses the shortest nonempty array of little-significance-order
    // uint32 words, including [0] for zero, not a 32-bit truncating seed.
    let words = [seed as u32, (seed >> 32) as u32,
                 (seed >> 64) as u32, (seed >> 96) as u32];
    let word_count = words.iter().rposition(|&w| w != 0).map_or(1, |p| p + 1);
    let mut state = [0u32; N];
    state[0] = 19650218;
    for i in 1..N {
        state[i] = mix(state[i-1], 1812433253).wrapping_add(i as u32);
    }
    let mut i = 1;
    for k in 0..N {
        let j = k % word_count;
        state[i] = (state[i] ^ mix(state[i-1], 1664525))
            .wrapping_add(words[j]).wrapping_add(j as u32);
        i += 1;
        if i == N {
            state[0] = state[N-1];
            i = 1;
        }
    }
    for _ in 0..N-1 {
        state[i] = (state[i] ^ mix(state[i-1], 1566083941)).wrapping_sub(i as u32);
        i += 1;
        if i == N {
            state[0] = state[N-1];
            i = 1;
        }
    }
    state[0] = 0x80000000;
    state
}

fn temper(mut x: u32) -> u32 {
    x ^= x >> 11;
    x ^= (x << 7) & 0x9d2c5680;
    x ^= (x << 15) & 0xefc60000;
    x ^ (x >> 18)
}

fn first_word(state: &[u32; N], index: usize) -> u32 {
    // The first two twist updates (index 0 and 1) depend only on untouched
    // initial-state entries. There is no need to compute subsequent words.
    debug_assert!(index < 2);
    let bits = (state[index] & 0x80000000) | (state[index+1] & 0x7fffffff);
    let revised = state[index+M] ^ (bits >> 1)
        ^ if (bits & 1) == 1 { 0x9908b0df } else { 0 };
    temper(revised)
}

pub fn first(seed: i128, pos: Pos) -> f64 {
    if seed < 0 {
        fail(pos, "ValueError: random.Random seed outside supported nonnegative signed i128 range");
    }
    let state = initial_state(seed as u128);
    let high = u64::from(first_word(&state, 0) >> 5);
    let low = u64::from(first_word(&state, 1) >> 6);
    // This 53-bit integer converts exactly to f64; power-of-two scaling
    // produces precisely the same result as CPython's genrand_res53.
    ((high << 26) | low) as f64 / 9007199254740992.0
}
