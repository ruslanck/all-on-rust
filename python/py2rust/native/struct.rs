// Standard-size integer fields with explicit byte order (never native layout).
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
use std::fmt;

#[derive(Clone, Copy)]
pub enum Format { U32Le, U32Be, I16Le }

/// The one-field return of struct.unpack is an immutable tuple, not a scalar.
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct One(pub i128);

impl One {
    pub fn len(&self) -> i128 { 1 }
    pub fn at(&self, index: i128, pos: Pos) -> i128 {
        if isize::try_from(index).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        match index { 0 | -1 => self.0, _ => fail(pos, "IndexError: tuple index out of range") }
    }
}

impl fmt::Display for One {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { write!(f, "({},)", self.0) }
}

impl Format {
    pub(super) fn encode(self, n: i128) -> Result<Bytes, &'static str> {
        Ok(match self {
            Self::U32Le | Self::U32Be => {
                let v = u32::try_from(n)
                    .map_err(|_| "struct.error: 'I' format requires 0 <= number <= 4294967295")?;
                let octets = if matches!(self, Self::U32Le) { v.to_le_bytes() } else { v.to_be_bytes() };
                Bytes::from_slice(&octets)
            }
            Self::I16Le => {
                let v = i16::try_from(n)
                    .map_err(|_| "struct.error: 'h' format requires -32768 <= number <= 32767")?;
                Bytes::from_slice(&v.to_le_bytes())
            }
        })
    }

    pub(super) fn decode(self, raw: &[u8]) -> Result<One, &'static str> {
        Ok(One(match self {
            Self::U32Le | Self::U32Be => {
                let octets = raw.try_into().map_err(|_| "struct.error: unpack requires a buffer of 4 bytes")?;
                i128::from(if matches!(self, Self::U32Le) { u32::from_le_bytes(octets) } else { u32::from_be_bytes(octets) })
            }
            Self::I16Le => {
                let octets = raw.try_into().map_err(|_| "struct.error: unpack requires a buffer of 2 bytes")?;
                i128::from(i16::from_le_bytes(octets))
            }
        }))
    }

    pub fn pack(self, value: i128, pos: Pos) -> Bytes {
        self.encode(value).unwrap_or_else(|msg| fail(pos, msg))
    }

    pub fn unpack(self, value: Bytes, pos: Pos) -> One {
        self.decode(value.as_slice()).unwrap_or_else(|msg| fail(pos, msg))
    }
}
