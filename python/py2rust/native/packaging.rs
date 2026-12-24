// Bounded PEP 440 grammar and order, independently implemented from the
// public specification. Native Rust only: no interpreter or regex package.
use std::cmp::Ordering;
use std::fmt;
use super::py_rt::{fail, Pos};

#[derive(Clone, Debug, Eq, PartialEq, Ord, PartialOrd)]
enum Local { Text(String), Number(u64) }

#[derive(Clone, Debug)]
pub struct Version {
    epoch: u64,
    release: Vec<u64>,
    pre: Option<(u8, u64)>,
    post: Option<u64>,
    dev: Option<u64>,
    local: Vec<Local>,
}

#[derive(Clone, Copy)]
enum ParseError { Invalid, Limit }
type Parsed<T> = Result<T, ParseError>;

struct Parser<'a> { s: &'a str, i: usize }
impl<'a> Parser<'a> {
    fn rest(&self) -> &'a str { &self.s[self.i..] }
    fn take(&mut self, prefix: &str) -> bool {
        if self.rest().starts_with(prefix) { self.i += prefix.len(); true } else { false }
    }
    fn sep(&mut self) {
        if matches!(self.rest().as_bytes().first(), Some(b'.'|b'_'|b'-')) { self.i += 1; }
    }
    fn digits(&mut self) -> Parsed<Option<u64>> {
        let start = self.i;
        while matches!(self.rest().as_bytes().first(), Some(b'0'..=b'9')) { self.i += 1; }
        if self.i == start { return Ok(None); }
        self.s[start..self.i].parse::<u64>().map(Some).map_err(|_| ParseError::Limit)
    }
    fn int(&mut self) -> Parsed<u64> { self.digits()?.ok_or(ParseError::Invalid) }
    fn label(&mut self, words: &[(&str, u8)]) -> Parsed<Option<(u8, u64)>> {
        let old = self.i;
        self.sep();
        for (word, rank) in words {
            if self.take(word) {
                self.sep();
                let n = self.digits()?.unwrap_or(0);
                return Ok(Some((*rank,n)));
            }
        }
        self.i = old;
        Ok(None)
    }
    fn local(&mut self) -> Parsed<Vec<Local>> {
        let mut result = Vec::new();
        if self.take("+") {
            loop {
                let start = self.i;
                while matches!(self.rest().as_bytes().first(), Some(b'0'..=b'9'|b'a'..=b'z')) {
                    self.i += 1;
                }
                if self.i == start { return Err(ParseError::Invalid); }
                let part = &self.s[start..self.i];
                if part.bytes().all(|b| b.is_ascii_digit()) {
                    result.push(Local::Number(part.parse::<u64>().map_err(|_| ParseError::Limit)?));
                } else {
                    result.push(Local::Text(part.into()));
                }
                let old=self.i;
                self.sep();
                if self.i == old { break; }
            }
        }
        Ok(result)
    }
}

fn ascii_repr(s: &str) -> String {
    // Match Python repr for ASCII strings: prefer single quotation marks,
    // unless a single quote occurs and a double quote does not.
    let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut res=String::new();
    res.push(quote);
    for c in s.chars() {
        match c {
            '\\' => res.push_str("\\\\"),
            '\n' => res.push_str("\\n"),
            '\r' => res.push_str("\\r"),
            '\t' => res.push_str("\\t"),
            c if c == quote => { res.push('\\'); res.push(c); },
            c if c.is_control() => res.push_str(&format!("\\x{:02x}", c as u32)),
            c => res.push(c),
        }
    }
    res.push(quote);
    res
}

impl Version {
    pub fn parse(input: &str, pos: Pos) -> Self {
        match Self::parse_inner(input) {
            Ok(v) => v,
            Err(ParseError::Limit) => fail(pos, "packaging.version.Version subset requires <=1024 ASCII bytes and numeric components <= u64::MAX"),
            Err(ParseError::Invalid) => fail(pos, &format!("packaging.version.InvalidVersion: Invalid version: {}", ascii_repr(input))),
        }
    }
    fn parse_inner(input: &str) -> Parsed<Self> {
        if input.len()>1024 || !input.is_ascii() { return Err(ParseError::Limit); }
        let lower=input.trim_matches(|c: char| matches!(c,'\u{9}'..='\u{d}'|'\u{1c}'..='\u{20}')).to_ascii_lowercase();
        let mut p=Parser { s:&lower, i:0 };
        p.take("v");
        let first = p.int()?;
        let (epoch, start) = if p.take("!") { (first,p.int()?) } else { (0,first) };
        let mut release=vec![start];
        while p.rest().starts_with('.') && matches!(p.rest().as_bytes().get(1),Some(b'0'..=b'9')) {
            p.i+=1;
            release.push(p.int()?);
        }
        let pre=p.label(&[("alpha",0),("a",0),("beta",1),("b",1),("preview",2),("pre",2),("rc",2),("c",2)])?;
        let post = if p.rest().starts_with('-') && matches!(p.rest().as_bytes().get(1),Some(b'0'..=b'9')) {
            p.i += 1; Some(p.int()?)
        } else {
            p.label(&[("post",0),("rev",0),("r",0)])?.map(|(_,n)| n)
        };
        let dev=p.label(&[("dev",0)])?.map(|(_,n)| n);
        let local=p.local()?;
        if !p.rest().is_empty() { return Err(ParseError::Invalid); }
        Ok(Self{epoch,release,pre,post,dev,local})
    }
    fn suffix(&self) -> (i8,u64,u8,u64,u8,u64) {
        let (pre_rank,pre_n)=match self.pre {
            Some((r,n))=>(r as i8,n),
            None if self.post.is_none() && self.dev.is_some() => (-1,0),
            None => (3,0),
        };
        let (post_rank,post_n)=match self.post { Some(n)=>(1,n), None=>(0,0) };
        let (dev_rank,dev_n)=match self.dev { Some(n)=>(0,n), None=>(1,0) };
        (pre_rank,pre_n,post_rank,post_n,dev_rank,dev_n)
    }
    fn trimmed_release(&self) -> &[u64] {
        let len=self.release.iter().rposition(|&n|n!=0).map(|i|i+1).unwrap_or(0);
        &self.release[..len]
    }
    pub fn epoch(&self)->i128 { self.epoch.into() }
    pub fn major(&self)->i128 { self.release[0].into() }
    pub fn minor(&self)->i128 { self.release.get(1).copied().unwrap_or(0).into() }
    pub fn micro(&self)->i128 { self.release.get(2).copied().unwrap_or(0).into() }
    pub fn base_version(&self)->String {
        let mut s=String::new();
        if self.epoch!=0 { s.push_str(&format!("{}!",self.epoch)); }
        for (i,n) in self.release.iter().enumerate() {
            if i>0 { s.push('.'); }
            s.push_str(&n.to_string());
        }
        s
    }
    pub fn public(&self)->String {
        let mut s=self.base_version();
        if let Some((r,n))=self.pre {
            s.push_str(match r { 0=>"a",1=>"b",_=>"rc" });
            s.push_str(&n.to_string());
        }
        if let Some(n)=self.post { s.push_str(&format!(".post{}",n)); }
        if let Some(n)=self.dev { s.push_str(&format!(".dev{}",n)); }
        s
    }
    pub fn is_prerelease(&self)->bool { self.pre.is_some() || self.dev.is_some() }
    pub fn is_postrelease(&self)->bool { self.post.is_some() }
    pub fn is_devrelease(&self)->bool { self.dev.is_some() }
}
impl Ord for Version {
    fn cmp(&self,other:&Self)->Ordering {
        self.epoch.cmp(&other.epoch)
            .then_with(||self.trimmed_release().cmp(other.trimmed_release()))
            .then_with(||self.suffix().cmp(&other.suffix()))
            .then_with(||self.local.cmp(&other.local))
    }
}
impl PartialOrd for Version { fn partial_cmp(&self, other:&Self)->Option<Ordering> { Some(self.cmp(other)) } }
impl PartialEq for Version { fn eq(&self,other:&Self)->bool { self.cmp(other)==Ordering::Equal } }
impl Eq for Version {}
impl fmt::Display for Version {
    fn fmt(&self,f:&mut fmt::Formatter<'_>)->fmt::Result {
        f.write_str(&self.public())?;
        for (i,part) in self.local.iter().enumerate() {
            f.write_str(if i==0 {"+"} else {"."})?;
            match part { Local::Number(n)=>write!(f,"{}",n)?,Local::Text(s)=>f.write_str(s)? }
        }
        Ok(())
    }
}
