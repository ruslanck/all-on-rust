// Native, deliberately narrow RIFF AVI metadata reader for a synthetic BGR24
// test clip. No FFmpeg, codec libraries, subprocesses, or arbitrary path lookup.
use super::py_rt::{fail,Pos};
const MAX_FILE:usize=4*1024*1024;
type Result<T>=std::result::Result<T,&'static str>;

fn le16(s:&[u8])->u16{u16::from_le_bytes(s.try_into().unwrap())}
fn le32(s:&[u8])->u32{u32::from_le_bytes(s.try_into().unwrap())}
fn word(data:&[u8],off:usize)->u32{le32(&data[off..off+4])}
fn take<'a>(s:&'a [u8],at:&mut usize,id:&[u8;4])->Result<&'a[u8]>{
    if *at>s.len()||s.len()-*at<8{return Err("truncated RIFF chunk header");}
    if &s[*at..*at+4]!=id{return Err("unexpected RIFF chunk");}
    let n=word(s,*at+4) as usize;
    if n>s.len()-*at-8 || n%2!=0{return Err("truncated or odd-sized RIFF chunk");}
    let start=*at+8;*at=start+n;
    Ok(&s[start..*at])
}
fn list<'a>(s:&'a[u8],at:&mut usize,kind:&[u8;4])->Result<&'a[u8]>{
    take(s,at,b"LIST")?.strip_prefix(kind).ok_or("unexpected RIFF list type")
}
fn exact_end(s:&[u8],at:usize)->Result<()>{
    if s.len()==at{Ok(())}else{Err("unexpected additional RIFF data")}
}
pub(super) fn parse(s:&[u8])->Result<(i128,f64)>{
    if s.len()>MAX_FILE{return Err("AVI exceeds 4194304-byte cap");}
    let mut at=0;let riff=take(s,&mut at,b"RIFF")?;exact_end(s,at)?;
    let avi=riff.strip_prefix(b"AVI ").ok_or("expected AVI form type")?;
    let mut at=0;let hdrl=list(avi,&mut at,b"hdrl")?;let movi=list(avi,&mut at,b"movi")?;exact_end(avi,at)?;
    let mut at=0;let avih=take(hdrl,&mut at,b"avih")?;let strl=list(hdrl,&mut at,b"strl")?;exact_end(hdrl,at)?;
    let mut at=0;let strh=take(strl,&mut at,b"strh")?;let strf=take(strl,&mut at,b"strf")?;exact_end(strl,at)?;
    if avih.len()!=56||strh.len()!=56||strf.len()!=40{return Err("invalid fixed AVI header sizes");}
    let (w,h,n,fps)=(word(avih,32),word(avih,36),word(avih,16),word(strh,24));
    if !(1..=64).contains(&w)||!(1..=64).contains(&h)||!(1..=256).contains(&n)
        ||!matches!(fps,1|2|4|5|10|20|25|50|100){
        return Err("AVI dimensions, frame count or integer frame rate outside subset");
    }
    let stride=(w*3).next_multiple_of(4);let size=stride*h;
    let avih_words=[1_000_000/fps,size*fps,0,0,n,0,1,size,w,h,0,0,0,0];
    if avih.chunks_exact(4).map(le32).ne(avih_words){return Err("AVI main header fields inconsistent");}
    if &strh[..8]!=b"vidsDIB "||word(strh,8)!=0||word(strh,12)!=0
        ||strh[16..48].chunks_exact(4).map(le32).ne([0,1,fps,0,n,size,u32::MAX,0])
        ||strh[48..].chunks_exact(2).map(le16).ne([0,0,w as u16,h as u16]){
        return Err("AVI single video stream header inconsistent");
    }
    let strf_words=[40,w,h,0x00180001,0,size,0,0,0,0];
    if strf.chunks_exact(4).map(le32).ne(strf_words){return Err("AVI format header not positive-height uncompressed BGR24");}
    let mut at=0;
    for _ in 0..n {
        let frame=take(movi,&mut at,b"00db")?;
        if frame.len()!=size as usize{return Err("AVI frame size mismatch");}
    }
    exact_end(movi,at)?;
    // All admitted rates divide 100, hence the pinned reference's progress
    // duration has exact hundredths; rates with a fractional minute crossing
    // are 2/4 fps, which are exactly binary representable.
    Ok((i128::from(n),f64::from(n)/f64::from(fps)))
}

#[cfg(all(target_os="linux",target_arch="x86_64"))]
mod linux {
    use super::{fail,parse,Pos,MAX_FILE};
    use std::{ffi::{c_char,c_int,c_uint},fs::{File,Metadata},io::{self,Read},
        os::{fd::{AsRawFd,FromRawFd},unix::fs::MetadataExt}};
    const O_DIRECTORY:c_int=0o200000;
    const O_NOFOLLOW:c_int=0o400000;
    const O_CLOEXEC:c_int=0o2000000;
    const O_PATH:c_int=0o10000000;
    const LOOKUP:c_int=O_PATH|O_NOFOLLOW|O_CLOEXEC;
    extern "C" {
        fn geteuid()->c_uint;
        fn open(path:*const c_char,flags:c_int,...)->c_int;
        fn openat(fd:c_int,name:*const c_char,flags:c_int,...)->c_int;
    }
    fn from_fd(fd:c_int)->io::Result<File>{
        if fd<0{Err(io::Error::last_os_error())}else{Ok(unsafe{File::from_raw_fd(fd)})}
    }
    fn meta(f:&File,pos:Pos)->Metadata{
        f.metadata().unwrap_or_else(|_|fail(pos,"imageio_ffmpeg: cannot verify local file metadata"))
    }
    fn private_dir(m:&Metadata)->bool{
        m.is_dir()&&m.uid()==unsafe{geteuid()}&&m.mode()&0o7777==0o700
    }
    fn acceptable(m:&Metadata)->bool {
        m.is_file()&&m.uid()==unsafe{geteuid()}&&m.nlink()==1
    }
    fn same(a:&Metadata,b:&Metadata)->bool{
        a.dev()==b.dev()&&a.ino()==b.ino()&&a.len()==b.len()
            &&a.mtime()==b.mtime()&&a.mtime_nsec()==b.mtime_nsec()
            &&a.ctime()==b.ctime()&&a.ctime_nsec()==b.ctime_nsec()
    }
    fn lookup(parent:&File,pos:Pos)->File{
        from_fd(unsafe{openat(parent.as_raw_fd(),b"clip.avi\0".as_ptr().cast(),LOOKUP)})
            .unwrap_or_else(|_|fail(pos,"imageio_ffmpeg: cannot inspect fixed clip.avi"))
    }
    pub(super) fn local(pos:Pos)->(i128,f64) {
        let parent=from_fd(unsafe{open(b".\0".as_ptr().cast(),LOOKUP|O_DIRECTORY)})
            .unwrap_or_else(|_|fail(pos,"imageio_ffmpeg: requires owner-private cwd 0700"));
        if !private_dir(&meta(&parent,pos)){fail(pos,"imageio_ffmpeg: requires owner-private cwd 0700");}
        let source=lookup(&parent,pos);let before=meta(&source,pos);
        // O_PATH|NOFOLLOW inspects the final entry without following the
        // symlink or opening a FIFO/device. Reopen only the verified inode.
        if !acceptable(&before){fail(pos,"imageio_ffmpeg: clip.avi must be an owned regular file without symlink or hardlink");}
        if before.len()>MAX_FILE as u64{fail(pos,"imageio_ffmpeg: AVI exceeds 4194304-byte cap");}
        let mut reader=File::open(format!("/proc/self/fd/{}",source.as_raw_fd()))
            .unwrap_or_else(|_|fail(pos,"imageio_ffmpeg: cannot reopen verified clip via procfs"));
        let opened=meta(&reader,pos);
        if !acceptable(&opened)||!same(&before,&opened){fail(pos,"imageio_ffmpeg: clip.avi identity changed");}
        let mut data=Vec::new();
        (&mut reader).take(MAX_FILE as u64+1).read_to_end(&mut data)
            .unwrap_or_else(|_|fail(pos,"imageio_ffmpeg: clip.avi read failed"));
        if data.len()>MAX_FILE {fail(pos,"imageio_ffmpeg: AVI exceeds 4194304-byte cap");}
        let after=meta(&reader,pos);let current=meta(&lookup(&parent,pos),pos);
        if !same(&before,&after)||!same(&after,&current)||data.len() as u64!=before.len()
            ||!acceptable(&after)||!acceptable(&current)||!private_dir(&meta(&parent,pos)){
            fail(pos,"imageio_ffmpeg: clip.avi identity or size changed");
        }
        parse(&data).unwrap_or_else(|e|fail(pos,&format!("imageio_ffmpeg: {e}")))
    }
}
#[cfg(not(all(target_os="linux",target_arch="x86_64")))]
fn local(pos:Pos)->(i128,f64){fail(pos,"imageio_ffmpeg: bounded AVI reader requires Linux x86_64")}
#[cfg(all(target_os="linux",target_arch="x86_64"))]
use linux::local;
pub fn frames(pos:Pos)->i128{local(pos).0}
pub fn seconds(pos:Pos)->f64{local(pos).1}
