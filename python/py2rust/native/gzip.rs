// RFC 1951 DEFLATE and RFC 1952 gzip, a bounded single-member decoder.
// No file access, external libraries, FFI, or execution of the payload.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};

const MAX_INPUT: usize = 1_048_576;
const MAX_OUTPUT: usize = 4_194_304;
type Result<T> = std::result::Result<T, &'static str>;

const fn crc_table() -> [u32; 256] {
    let mut table = [0; 256];
    let mut i = 0;
    while i < 256 {
        let mut c = i as u32;
        let mut j = 0;
        while j < 8 {
            c = if c & 1 != 0 { (c >> 1) ^ 0xedb88320 } else { c >> 1 };
            j += 1;
        }
        table[i] = c;
        i += 1;
    }
    table
}
const CRC_TABLE: [u32; 256] = crc_table();
fn crc32(data: &[u8]) -> u32 {
    let mut crc = !0u32;
    for &b in data {
        crc = (crc >> 8) ^ CRC_TABLE[((crc ^ u32::from(b)) & 255) as usize];
    }
    !crc
}
fn le16(s: &[u8]) -> u16 { u16::from_le_bytes([s[0], s[1]]) }
fn le32(s: &[u8]) -> u32 { u32::from_le_bytes([s[0], s[1], s[2], s[3]]) }

struct Bits<'a> {
    bytes: &'a [u8],
    bit: usize,
}
impl<'a> Bits<'a> {
    fn take(&mut self, n: usize) -> Result<usize> {
        if self.bit + n > self.bytes.len() * 8 { return Err("truncated DEFLATE stream"); }
        let mut v = 0;
        for shift in 0..n {
            v |= usize::from((self.bytes[self.bit / 8] >> (self.bit % 8)) & 1) << shift;
            self.bit += 1;
        }
        Ok(v)
    }
    fn align(&mut self) { self.bit = self.bit.div_ceil(8) * 8; }
    fn aligned(&mut self, n: usize) -> Result<&'a [u8]> {
        self.align();
        let start = self.bit / 8;
        let end = start + n;
        let result = self.bytes.get(start..end).ok_or("truncated DEFLATE stream")?;
        self.bit = end * 8;
        Ok(result)
    }
}

// Canonical codes read in MSB-first code order, although transport bytes and
// extra-bit integer fields in DEFLATE are read least-significant bit first.
struct Huffman {
    count: [usize; 16],
    first_code: [usize; 16],
    first_index: [usize; 16],
    symbols: Vec<usize>,
}
impl Huffman {
    fn new(lengths: &[u8], allow_single: bool, allow_empty: bool) -> Result<Self> {
        let mut count = [0usize; 16];
        for &n in lengths {
            if n > 15 { return Err("invalid Huffman code length"); }
            if n != 0 { count[n as usize] += 1; }
        }
        let used: usize = count.iter().sum();
        if used == 0 && !allow_empty { return Err("empty Huffman alphabet"); }
        let mut slots = 1i32;
        for &c in &count[1..] {
            slots = slots * 2 - c as i32;
            if slots < 0 { return Err("oversubscribed Huffman tree"); }
        }
        if slots != 0 && !(allow_empty && used == 0) &&
            !(allow_single && used == 1 && count[1] == 1) {
            return Err("incomplete Huffman tree");
        }
        let (mut first_code, mut first_index) = ([0usize; 16], [0usize; 16]);
        for n in 1..16 {
            first_code[n] = (first_code[n - 1] + count[n - 1]) << 1;
            first_index[n] = first_index[n - 1] + count[n - 1];
        }
        let mut symbols = vec![0; used];
        let mut next = first_index;
        for (sym, &len) in lengths.iter().enumerate() {
            if len != 0 {
                symbols[next[len as usize]] = sym;
                next[len as usize] += 1;
            }
        }
        Ok(Self { count, first_code, first_index, symbols })
    }
    fn symbol(&self, bits: &mut Bits<'_>) -> Result<usize> {
        if self.symbols.is_empty() { return Err("missing distance alphabet"); }
        let mut code = 0;
        for n in 1..16 {
            code = (code << 1) | bits.take(1)?;
            if code >= self.first_code[n] {
                let delta = code - self.first_code[n];
                if delta < self.count[n] {
                    return Ok(self.symbols[self.first_index[n] + delta]);
                }
            }
        }
        Err("invalid Huffman symbol")
    }
}
const LENGTH_BASE: [usize; 29] = [3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258];
const LENGTH_EXTRA: [usize; 29] = [0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0];
const DIST_BASE: [usize; 30] = [1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577];
const DIST_EXTRA: [usize; 30] = [0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
const CODE_ORDER: [usize; 19] = [16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];

fn fixed() -> Result<(Huffman, Huffman)> {
    let mut lengths = [8u8; 288];
    lengths[144..256].fill(9);
    lengths[256..280].fill(7);
    Ok((Huffman::new(&lengths, false, false)?, Huffman::new(&[5; 32], false, false)?))
}
fn dynamic(bits: &mut Bits<'_>) -> Result<(Huffman, Huffman)> {
    let lit_n = bits.take(5)? + 257;
    let dist_n = bits.take(5)? + 1;
    let code_n = bits.take(4)? + 4;
    if lit_n > 286 || dist_n > 30 { return Err("invalid dynamic alphabet size"); }
    let mut code_lengths = [0u8; 19];
    for &sym in &CODE_ORDER[..code_n] { code_lengths[sym] = bits.take(3)? as u8; }
    let codes = Huffman::new(&code_lengths, false, false)?;
    let total = lit_n + dist_n;
    let mut lengths = Vec::with_capacity(total);
    while lengths.len() < total {
        let (len, repeat) = match codes.symbol(bits)? {
            n @ 0..=15 => (n as u8, 1),
            16 => (*lengths.last().ok_or("repeat without prior code length")?, bits.take(2)? + 3),
            17 => (0, bits.take(3)? + 3),
            18 => (0, bits.take(7)? + 11),
            _ => return Err("invalid code length symbol"),
        };
        if lengths.len() + repeat > total { return Err("code length repeat exceeds alphabet"); }
        lengths.resize(lengths.len() + repeat, len);
    }
    if lengths[256] == 0 { return Err("missing end-of-block symbol"); }
    Ok((Huffman::new(&lengths[..lit_n], true, false)?,
        Huffman::new(&lengths[lit_n..], true, true)?))
}
fn ensure_room(out: &[u8], more: usize) -> Result<()> {
    if more > MAX_OUTPUT - out.len() { return Err("decompressed output exceeds 4194304 bytes"); }
    Ok(())
}
fn compressed(bits: &mut Bits<'_>, out: &mut Vec<u8>, lit: &Huffman, dist: &Huffman) -> Result<()> {
    loop {
        match lit.symbol(bits)? {
            n @ 0..=255 => { ensure_room(out, 1)?; out.push(n as u8); }
            256 => return Ok(()),
            n @ 257..=285 => {
                let i = n - 257;
                let len = LENGTH_BASE[i] + bits.take(LENGTH_EXTRA[i])?;
                let d = dist.symbol(bits)?;
                if d >= 30 { return Err("reserved DEFLATE distance symbol"); }
                let distance = DIST_BASE[d] + bits.take(DIST_EXTRA[d])?;
                if distance > out.len() { return Err("DEFLATE distance exceeds output history"); }
                ensure_room(out, len)?;
                for _ in 0..len { out.push(out[out.len() - distance]); }
            }
            _ => return Err("reserved DEFLATE literal/length symbol"),
        }
    }
}
fn inflate(payload: &[u8]) -> Result<Vec<u8>> {
    let mut bits = Bits { bytes: payload, bit: 0 };
    let mut out = Vec::new();
    let mut fixed_trees = None;
    loop {
        let last = bits.take(1)? != 0;
        match bits.take(2)? {
            0 => {
                let header = bits.aligned(4)?;
                let len = le16(header);
                if len != !le16(&header[2..]) { return Err("invalid stored-block length complement"); }
                ensure_room(&out, len as usize)?;
                out.extend_from_slice(bits.aligned(len as usize)?);
            }
            1 => {
                if fixed_trees.is_none() { fixed_trees = Some(fixed()?); }
                let (lit, dist) = fixed_trees.as_ref().unwrap();
                compressed(&mut bits, &mut out, lit, dist)?;
            }
            2 => {
                let (lit, dist) = dynamic(&mut bits)?;
                compressed(&mut bits, &mut out, &lit, &dist)?;
            }
            _ => return Err("reserved DEFLATE block type"),
        }
        if last { break; }
    }
    // Padding bits in the last byte are permitted; additional whole bytes
    // are not, even if zero. No concatenated members or trailing padding.
    if bits.bit.div_ceil(8) != payload.len() { return Err("extra bytes after DEFLATE member"); }
    Ok(out)
}

fn header(data: &[u8], trailer: usize) -> Result<usize> {
    if trailer < 10 { return Err("truncated gzip header"); }
    if data[..2] != [0x1f, 0x8b] { return Err("invalid gzip magic"); }
    if data[2] != 8 { return Err("unsupported gzip compression method"); }
    let flags = data[3];
    if flags & 0xe0 != 0 { return Err("reserved gzip header flags"); }
    let mut i = 10;
    if flags & 4 != 0 {
        if i + 2 > trailer { return Err("truncated gzip extra field"); }
        let n = usize::from(le16(&data[i..]));
        i += 2;
        if i + n > trailer { return Err("truncated gzip extra field"); }
        i += n;
    }
    for flag in [8, 16] {
        if flags & flag != 0 {
            let n = data[i..trailer].iter().position(|&b| b == 0).ok_or("unterminated gzip header string")?;
            i += n + 1;
        }
    }
    if flags & 2 != 0 {
        if i + 2 > trailer { return Err("truncated gzip header CRC"); }
        if crc32(&data[..i]) as u16 != le16(&data[i..]) { return Err("gzip header CRC mismatch"); }
        i += 2;
    }
    Ok(i)
}

pub(super) fn decode(data: &[u8]) -> Result<Vec<u8>> {
    if data.len() > MAX_INPUT { return Err("compressed input exceeds 1048576 bytes"); }
    if data.len() < 18 { return Err("truncated gzip member"); }
    let trailer = data.len() - 8;
    let start = header(data, trailer)?;
    let size = le32(&data[trailer + 4..]);
    if size as usize > MAX_OUTPUT { return Err("decompressed output exceeds 4194304 bytes"); }
    let output = inflate(&data[start..trailer])?;
    if le32(&data[trailer..]) != crc32(&output) { return Err("gzip CRC32 mismatch"); }
    if size as usize != output.len() { return Err("gzip ISIZE mismatch"); }
    Ok(output)
}

pub fn decompress(data: Bytes, pos: Pos) -> Bytes {
    Bytes::from_vec(decode(data.as_slice()).unwrap_or_else(|e| fail(pos, &format!("gzip.decompress: {e}"))))
}
