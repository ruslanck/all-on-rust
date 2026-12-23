// Strict bounded uncompressed POSIX USTAR listing; never extracts or opens paths.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
use std::rc::Rc;
type Result<T> = std::result::Result<T, &'static str>;
const MAX_WIRE: usize = 65_536;
const BLOCK: usize = 512;
const BAD: &str = "ReadError: invalid USTAR framing";
const UNSUP: &str = "unsupported USTAR subset feature";

fn zero(b: &[u8]) -> bool { b.iter().all(|&x| x == 0) }
fn ascii(b: &[u8]) -> Result<&str> {
    let n = b.iter().position(|&x| x == 0).unwrap_or(b.len());
    if !zero(&b[n..]) || !b[..n].iter().all(|x| (32..=126).contains(x)) {
        return Err("USTAR text must be printable ASCII with zero padding");
    }
    Ok(std::str::from_utf8(&b[..n]).unwrap())
}
// Printable octal digits, optional leading spaces and NUL/trailing spaces.
// No signed/binary/GNU numbers, interior spaces or junk after a terminator.
fn octal(b: &[u8]) -> Result<u64> {
    let n = b.iter().position(|&x| x == 0).unwrap_or(b.len());
    if !b[n..].iter().all(|&x| x == 0 || x == b' ') { return Err(BAD); }
    let body = &b[..n];
    let begin = body.iter().position(|&x| x != b' ').unwrap_or(n);
    let end = body.iter().rposition(|&x| x != b' ').map_or(begin, |x| x+1);
    let mut value = 0u64;
    for &d in &body[begin..end] {
        if !(b'0'..=b'7').contains(&d) { return Err("invalid USTAR octal field"); }
        value = value.checked_mul(8).and_then(|v| v.checked_add(u64::from(d-b'0'))).ok_or(BAD)?;
    }
    Ok(value)
}
pub(super) fn parse(wire: &[u8]) -> Result<Vec<String>> {
    if wire.len() > MAX_WIRE { return Err("USTAR wire exceeds 65536 bytes"); }
    if wire.len() < 2*BLOCK || wire.len() % BLOCK != 0 { return Err(BAD); }
    let mut names = Vec::new();
    let mut pos = 0usize;
    loop {
        let header = wire.get(pos..pos+BLOCK).ok_or(BAD)?;
        if zero(header) {
            if wire.len()-pos < 2*BLOCK || !zero(&wire[pos..]) { return Err(BAD); }
            return Ok(names);
        }
        if &header[257..265] != b"ustar\x0000" || !zero(&header[157..257]) || !zero(&header[500..]) {
            return Err(UNSUP);
        }
        let expected = octal(&header[148..156])?;
        let actual: u64 = header.iter().enumerate().map(|(i,&b)|
            if (148..156).contains(&i) { 32 } else { u64::from(b) }).sum();
        if expected != actual { return Err("ReadError: USTAR header checksum mismatch"); }
        for f in [100..108,108..116,116..124,136..148] { octal(&header[f])?; }
        if octal(&header[329..337])? != 0 || octal(&header[337..345])? != 0 {
            return Err(UNSUP);
        }
        ascii(&header[265..297])?; ascii(&header[297..329])?;
        let size = usize::try_from(octal(&header[124..136])?).map_err(|_| BAD)?;
        if size > MAX_WIRE { return Err("USTAR member size exceeds wire bound"); }
        let mut name = ascii(&header[..100])?;
        let directory = match header[156] {
            b'5' => true,
            0 => name.ends_with('/'),
            b'0' => false,
            _ => return Err(UNSUP),
        };
        if directory {
            if size != 0 { return Err(UNSUP); }
            name = name.trim_end_matches('/');
        }
        let prefix = ascii(&header[345..500])?;
        if name.is_empty() && prefix.is_empty() { return Err("empty USTAR member name"); }
        let mut full = if prefix.is_empty() { name.to_owned() } else { format!("{prefix}/{name}") };
        if directory { full.truncate(full.trim_end_matches('/').len()); }
        if full.is_empty() { return Err("empty USTAR member name"); }
        if names.len() == 126 { return Err("USTAR member count exceeds 126"); }
        names.push(full);
        let start = pos+BLOCK;
        let end = start.checked_add(size).ok_or(BAD)?;
        let next = start.checked_add(size.div_ceil(BLOCK)*BLOCK).ok_or(BAD)?;
        if !zero(wire.get(end..next).ok_or(BAD)?) { return Err("nonzero USTAR member padding"); }
        pos = next;
    }
}

#[derive(Clone)]
pub struct Archive(Names);
impl Archive {
    pub fn new(data: Bytes, pos: Pos) -> Self {
        let names = parse(data.as_slice()).unwrap_or_else(|e| fail(pos, &format!("tarfile.open: {e}")));
        Self(Names(names.into()))
    }
    pub fn getnames(&self) -> Names { self.0.clone() }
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
