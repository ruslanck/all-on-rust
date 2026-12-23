// Read-only bounded ZIP32 subset over an inaccessible inline BytesIO source.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
use std::rc::Rc;
type Result<T> = std::result::Result<T, &'static str>;
const MAX_WIRE: usize = 65_536;
const MAX_RAW: usize = 4_194_304;
const BAD: &str = "BadZipFile: invalid ZIP framing";
const UNSUP: &str = "unsupported ZIP subset feature";

#[derive(Clone, Debug)]
pub(super) struct Entry {
    pub(super) name: String,
    start: usize,
    end: usize,
    method: u16,
    raw_len: usize,
    crc: u32,
}
fn u16le(x: &[u8], i: usize) -> u16 { u16::from_le_bytes(x[i..i+2].try_into().unwrap()) }
fn u32le(x: &[u8], i: usize) -> u32 { u32::from_le_bytes(x[i..i+4].try_into().unwrap()) }
// All wire indexing follows checked framing. Lengths are bounded before allocation.
fn take(wire: &[u8], start: usize, n: usize) -> Result<&[u8]> {
    wire.get(start..start.checked_add(n).ok_or(BAD)?).ok_or(BAD)
}
pub(super) fn parse(wire: &[u8]) -> Result<Vec<Entry>> {
    if wire.len() > MAX_WIRE { return Err("ZIP wire exceeds 65536 bytes"); }
    let off = wire.len().checked_sub(22).ok_or(BAD)?;
    let end = take(wire, off, 22)?;
    if &end[..4] != b"PK\x05\x06" { return Err(BAD); }
    let count = u16le(end, 10) as usize;
    if u16le(end, 4) != 0 || u16le(end, 6) != 0 || u16le(end, 8) as usize != count || u16le(end, 20) != 0 {
        return Err(UNSUP);
    }
    if count > 256 { return Err("ZIP entry count exceeds 256"); }
    let central = u32le(end, 16) as usize;
    let size = u32le(end, 12) as usize;
    if central.checked_add(size) != Some(off) { return Err(BAD); }
    let mut p = central;
    let mut entries: Vec<Entry> = Vec::with_capacity(count);
    let mut ranges = Vec::with_capacity(count);
    for _ in 0..count {
        let c = take(&wire[..off], p, 46)?;
        if &c[..4] != b"PK\x01\x02" { return Err(BAD); }
        let needed = u16le(c, 6);
        let flags = u16le(c, 8);
        let method = u16le(c, 10);
        if needed > 20 || !matches!(method, 0 | 8) ||
            flags & !(if method == 8 { 0x0806 } else { 0x0800 }) != 0 ||
            u16le(c, 30) != 0 || u16le(c, 32) != 0 || u16le(c, 34) != 0 {
            return Err(UNSUP);
        }
        let crc = u32le(c, 16);
        let compressed = u32le(c, 20) as usize;
        let raw_len = u32le(c, 24) as usize;
        if raw_len > MAX_RAW { return Err("ZIP entry exceeds 4194304 uncompressed bytes"); }
        if method == 0 && compressed != raw_len { return Err(BAD); }
        let name_len = u16le(c, 28) as usize;
        if !(1..=1024).contains(&name_len) { return Err("ZIP name length outside 1..1024 bytes"); }
        let name = take(&wire[..off], p + 46, name_len)?;
        if !name.iter().all(|n| (32..=126).contains(n)) { return Err("ZIP names must be printable ASCII"); }
        let name = std::str::from_utf8(name).unwrap();
        if entries.iter().any(|e| e.name == name) { return Err("duplicate ZIP name"); }
        let local = u32le(c, 42) as usize;
        let l = take(&wire[..central], local, 30)?;
        // Version-needed, flags, method, DOS timestamp, CRC, both sizes and
        // raw filename must agree exactly with the corresponding central record.
        if &l[..4] != b"PK\x03\x04" || l[4..26] != c[6..28] ||
            u16le(l, 26) as usize != name_len || u16le(l, 28) != 0 {
            return Err(BAD);
        }
        let name_at = local.checked_add(30).ok_or(BAD)?;
        if take(&wire[..central], name_at, name_len)? != name.as_bytes() { return Err(BAD); }
        let start = name_at.checked_add(name_len).ok_or(BAD)?;
        take(&wire[..central], start, compressed)?;
        let end = start.checked_add(compressed).ok_or(BAD)?;
        ranges.push((local, end));
        entries.push(Entry { name: name.to_owned(), start, end, method, raw_len, crc });
        p += 46 + name_len;
    }
    if p != off { return Err(BAD); }
    // A single archive beginning at byte zero. No prefix, overlay, gaps,
    // descriptors, shared local records, overlapping records or trailing bytes.
    ranges.sort_unstable();
    let mut next = 0;
    for (start, end) in ranges {
        if start != next { return Err(BAD); }
        next = end;
    }
    if next != central { return Err(BAD); }
    Ok(entries)
}

pub(super) fn read_entry(wire: &[u8], entries: &[Entry], name: &str) -> Result<Vec<u8>> {
    let entry = entries.iter().find(|e| e.name == name).ok_or("KeyError: ZIP member not found")?;
    let payload = wire.get(entry.start..entry.end).ok_or(BAD)?;
    let out = if entry.method == 0 { payload.to_vec() } else {
        super::py_gzip::inflate_zip(payload)?
    };
    if out.len() != entry.raw_len { return Err("BadZipFile: ZIP uncompressed size mismatch"); }
    if super::py_gzip::crc32_zip(&out) != entry.crc { return Err("BadZipFile: ZIP CRC32 mismatch"); }
    Ok(out)
}

#[derive(Clone)]
pub struct Archive(Rc<(Bytes, Vec<Entry>)>);

impl Archive {
    pub fn new(data: Bytes, pos: Pos) -> Self {
        let entries = parse(data.as_slice()).unwrap_or_else(|e| fail(pos, &format!("zipfile.ZipFile: {e}")));
        Self(Rc::new((data, entries)))
    }
    pub fn namelist(&self) -> Names {
        Names(self.0.1.iter().map(|e| e.name.clone()).collect::<Vec<_>>().into())
    }
    pub fn read(&self, name: String, pos: Pos) -> Bytes {
        Bytes::from_vec(read_entry(self.0.0.as_slice(), &self.0.1, &name)
                        .unwrap_or_else(|e| fail(pos, &format!("zipfile.ZipFile.read: {e}"))))
    }
}

#[derive(Clone, PartialEq)]
pub struct Names(Rc<[String]>);
impl Names {
    pub fn len(&self) -> i128 { self.0.len() as i128 }
    pub fn at(&self, index: i128, pos: Pos) -> String {
        if isize::try_from(index).is_err() { fail(pos, "IndexError: cannot fit 'int' into an index-sized integer"); }
        let i = if index < 0 { self.len() + index } else { index };
        if !(0..self.len()).contains(&i) { fail(pos, "IndexError: list index out of range"); }
        self.0[i as usize].clone()
    }
    pub fn cells(self) -> impl Iterator<Item=String> { (0..self.0.len()).map(move |i| self.0[i].clone()) }
    pub fn text(&self) -> String {
        // Names are printable ASCII. Python prefers single quotes unless only
        // single quotes occur; escape both the delimiter and backslashes.
        let mut out = String::from("[");
        for (i, name) in self.0.iter().enumerate() {
            if i != 0 { out.push_str(", "); }
            let quote = if name.contains('\'') && !name.contains('"') { '"' } else { '\'' };
            out.push(quote);
            for c in name.chars() {
                if c == '\\' || c == quote { out.push('\\'); }
                out.push(c);
            }
            out.push(quote);
        }
        out.push(']');
        out
    }
}
