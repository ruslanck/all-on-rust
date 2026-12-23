// Bounded bzip2 stream decoder: MSB-first framing, canonical Huffman,
// MTF/RLE2, inverse BWT, RLE1, and block/combined CRC verification.
// Historical randomized blocks are deliberately outside the subset.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const MAX_INPUT: usize = 4_300_000;
const MAX_OUTPUT: usize = 4_194_304;
const MAX_BLOCKS: usize = 4096;
const MAX_SELECTORS: usize = 18002;
type Result<T> = std::result::Result<T, &'static str>;

struct Bits<'a> {
    wire: &'a [u8],
    bit: usize,
}
impl Bits<'_> {
    fn take(&mut self, n: usize) -> Result<u64> {
        if n > 48 || self.bit + n > self.wire.len() * 8 {
            return Err("truncated bzip2 stream");
        }
        let mut v = 0u64;
        for _ in 0..n {
            v = (v << 1) | u64::from((self.wire[self.bit / 8] >> (7 - self.bit % 8)) & 1);
            self.bit += 1;
        }
        Ok(v)
    }
    fn end(&mut self) -> Result<()> {
        let n = (8 - self.bit % 8) % 8;
        if self.take(n)? != 0 { return Err("nonzero bzip2 padding bits"); }
        if self.bit != self.wire.len() * 8 { return Err("trailing bytes after bzip2 stream"); }
        Ok(())
    }
}

const fn crc_table() -> [u32; 256] {
    let mut table = [0; 256];
    let mut i = 0;
    while i < 256 {
        let mut c = (i as u32) << 24;
        let mut j = 0;
        while j < 8 {
            c = if c & 0x80000000 != 0 { (c << 1) ^ 0x04c11db7 } else { c << 1 };
            j += 1;
        }
        table[i] = c;
        i += 1;
    }
    table
}
const CRC_TABLE: [u32; 256] = crc_table();
fn crc32(data: &[u8]) -> u32 {
    let mut c = !0u32;
    for &b in data {
        c = (c << 8) ^ CRC_TABLE[((c >> 24) ^ u32::from(b)) as usize];
    }
    !c
}

// Canonical codes ordered by length, then symbol number.
struct Huffman {
    start: [usize; 21],
    count: [usize; 21],
    first_code: [u32; 21],
    symbols: Vec<usize>,
}
impl Huffman {
    fn new(lengths: &[usize]) -> Result<Self> {
        let mut count = [0usize; 21];
        for &n in lengths {
            if !(1..=20).contains(&n) { return Err("invalid bzip2 Huffman length"); }
            count[n] += 1;
        }
        let mut start = [0; 21];
        let mut first_code = [0u32; 21];
        let mut symbols = Vec::with_capacity(lengths.len());
        let mut code = 0;
        for n in 1..=20 {
            code <<= 1;
            first_code[n] = code;
            if code + count[n] as u32 > 1u32 << n {
                return Err("oversubscribed bzip2 Huffman tree");
            }
            start[n] = symbols.len();
            for (s, &len) in lengths.iter().enumerate() {
                if len == n { symbols.push(s); }
            }
            code += count[n] as u32;
        }
        Ok(Self { start, count, first_code, symbols })
    }
    fn symbol(&self, bits: &mut Bits<'_>) -> Result<usize> {
        let mut code = 0;
        for n in 1..=20 {
            code = (code << 1) | bits.take(1)? as u32;
            if let Some(offset) = code.checked_sub(self.first_code[n]) {
                if (offset as usize) < self.count[n] {
                    return Ok(self.symbols[self.start[n] + offset as usize]);
                }
            }
        }
        Err("invalid bzip2 Huffman code")
    }
}

fn read_mtf(bits: &mut Bits<'_>, block_limit: usize) -> Result<Vec<u8>> {
    let flags = bits.take(16)? as u16;
    let mut alphabet = Vec::new();
    for group in 0..16 {
        if flags & (1 << (15 - group)) != 0 {
            let mask = bits.take(16)? as u16;
            for k in 0..16 {
                if mask & (1 << (15 - k)) != 0 { alphabet.push((16 * group + k) as u8); }
            }
        }
    }
    if alphabet.is_empty() { return Err("empty bzip2 alphabet"); }
    let alpha_size = alphabet.len() + 2;
    let eob = alpha_size - 1;
    let groups = bits.take(3)? as usize;
    if !(2..=6).contains(&groups) { return Err("invalid bzip2 Huffman group count"); }
    let select_count = bits.take(15)? as usize;
    if select_count == 0 || select_count > MAX_SELECTORS {
        return Err("invalid bzip2 selector count");
    }
    let mut mtf: Vec<usize> = (0..groups).collect();
    let mut selectors = Vec::with_capacity(select_count);
    for _ in 0..select_count {
        let mut pos = 0;
        while bits.take(1)? != 0 {
            pos += 1;
            if pos >= groups { return Err("invalid bzip2 selector"); }
        }
        let group = mtf.remove(pos);
        mtf.insert(0, group);
        selectors.push(group);
    }
    let mut tables = Vec::with_capacity(groups);
    for _ in 0..groups {
        let mut len = bits.take(5)? as i32;
        let mut lengths = Vec::with_capacity(alpha_size);
        for _ in 0..alpha_size {
            loop {
                if !(1..=20).contains(&len) { return Err("invalid bzip2 Huffman length"); }
                if bits.take(1)? == 0 { break; }
                len += if bits.take(1)? == 0 { 1 } else { -1 };
            }
            lengths.push(len as usize);
        }
        tables.push(Huffman::new(&lengths)?);
    }
    let mut out = Vec::new();
    let mut symbol_index = 0usize;
    let mut next = || -> Result<usize> {
        let group = *selectors.get(symbol_index / 50).ok_or("bzip2 selectors exhausted")?;
        symbol_index += 1;
        tables[group].symbol(bits)
    };
    let mut symbol = next()?;
    while symbol != eob {
        if symbol <= 1 {
            let mut run = 0usize;
            let mut power = 1usize;
            while symbol <= 1 {
                let add = power * (symbol + 1);
                // Each power is bounded by the previous successful run plus one.
                if add > block_limit - out.len() - run {
                    return Err("bzip2 block exceeds declared block size");
                }
                run += add;
                power *= 2;
                symbol = next()?;
            }
            out.resize(out.len() + run, alphabet[0]);
        } else {
            if out.len() == block_limit { return Err("bzip2 block exceeds declared block size"); }
            let index = symbol - 1;
            if index >= alphabet.len() { return Err("invalid bzip2 MTF symbol"); }
            let byte = alphabet.remove(index);
            alphabet.insert(0, byte);
            out.push(byte);
            symbol = next()?;
        }
    }
    // A stream generated by standard bzip2 uses every declared selector.
    if symbol_index.div_ceil(50) != selectors.len() {
        return Err("unused bzip2 selectors");
    }
    if out.is_empty() { return Err("empty bzip2 block"); }
    Ok(out)
}

fn append_block(bwt: &[u8], origin: usize, output: &mut Vec<u8>) -> Result<()> {
    if origin >= bwt.len() { return Err("invalid bzip2 origin pointer"); }
    let mut counts = [0usize; 256];
    for &b in bwt { counts[b as usize] += 1; }
    let mut offset = 0;
    for count in &mut counts {
        let n = *count;
        *count = offset;
        offset += n;
    }
    let mut link = vec![0u32; bwt.len()];
    for (i, &b) in bwt.iter().enumerate() {
        let slot = &mut counts[b as usize];
        link[*slot] = i as u32;
        *slot += 1;
    }
    // Reconstruct bytes of the pre-BWT string in order and undo first RLE.
    let mut pos = origin;
    let mut previous = 0;
    let mut same = 0;
    for _ in 0..bwt.len() {
        pos = link[pos] as usize;
        let b = bwt[pos];
        if same == 4 {
            let count = usize::from(b);
            if count > MAX_OUTPUT - output.len() {
                return Err("bzip2 output exceeds 4194304 bytes");
            }
            output.resize(output.len() + count, previous);
            same = 0;
        } else {
            if output.len() == MAX_OUTPUT { return Err("bzip2 output exceeds 4194304 bytes"); }
            output.push(b);
            same = if same != 0 && previous == b { same + 1 } else { 1 };
            previous = b;
        }
    }
    if same == 4 { return Err("truncated bzip2 RLE count"); }
    Ok(())
}

pub(super) fn decode(wire: &[u8]) -> Result<Vec<u8>> {
    if wire.len() > MAX_INPUT { return Err("compressed input exceeds 4300000 bytes"); }
    if wire.len() < 4 { return Err("truncated bzip2 header"); }
    if &wire[..3] != b"BZh" || !(b'1'..=b'9').contains(&wire[3]) {
        return Err("invalid bzip2 header");
    }
    let max_block = usize::from(wire[3] - b'0') * 100_000;
    let mut bits = Bits { wire, bit: 32 };
    let mut output = Vec::new();
    let mut combined = 0u32;
    let mut blocks = 0;
    loop {
        match bits.take(48)? {
            0x314159265359 => {
                if blocks == MAX_BLOCKS { return Err("too many bzip2 blocks"); }
                blocks += 1;
                let wanted_crc = bits.take(32)? as u32;
                if bits.take(1)? != 0 { return Err("randomized bzip2 blocks are unsupported"); }
                let origin = bits.take(24)? as usize;
                if origin >= max_block { return Err("invalid bzip2 origin pointer"); }
                let bwt = read_mtf(&mut bits, max_block)?;
                let start = output.len();
                append_block(&bwt, origin, &mut output)?;
                let crc = crc32(&output[start..]);
                if crc != wanted_crc { return Err("bzip2 block CRC mismatch"); }
                combined = combined.rotate_left(1) ^ crc;
            }
            0x177245385090 => {
                if bits.take(32)? as u32 != combined { return Err("bzip2 combined CRC mismatch"); }
                bits.end()?;
                return Ok(output);
            }
            _ => return Err("invalid bzip2 block marker"),
        }
    }
}

pub fn decompress(data: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(decode(data.as_slice()).unwrap_or_else(|e| fail(pos, &format!("bz2.decompress: {e}"))))
}
