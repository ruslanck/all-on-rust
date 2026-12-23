// Single-stream XZ reader (XZ file format 1.2.1) and bounded LZMA2 decoder.
// No filesystem, external decoder, or allocation based on declared dictionary size.
use super::py_bytes::Bytes;
use super::py_rt::{fail, Pos};
type Result<T> = std::result::Result<T, &'static str>;
const MAX_INPUT: usize = 4_300_000;
const MAX_OUTPUT: usize = 4_194_304;
const MAX_BLOCKS: usize = 4096;
const MAX_CHUNKS: usize = 65536;
const INIT: u16 = 1024;

struct Reader<'a> { data: &'a [u8], p: usize }
impl<'a> Reader<'a> {
    fn new(data: &'a [u8]) -> Self { Self {data,p:0} }
    fn take(&mut self, n:usize)->Result<&'a [u8]> {
        let end=self.p.checked_add(n).ok_or("XZ length overflow")?;
        let s=self.data.get(self.p..end).ok_or("truncated XZ stream")?;
        self.p=end; Ok(s)
    }
    fn byte(&mut self)->Result<u8>{Ok(self.take(1)?[0])}
    fn u16be(&mut self)->Result<usize>{Ok(u16::from_be_bytes(self.take(2)?.try_into().unwrap()) as usize)}
    fn vli(&mut self)->Result<usize>{
        let mut v=0u64;
        for i in 0..9 {
            let b=self.byte()?;
            v|=u64::from(b&127)<<(7*i);
            if b&128==0 {
                if i>0 && b==0 {return Err("noncanonical XZ integer")}
                return usize::try_from(v).map_err(|_|"XZ size overflow")
            }
        }
        Err("invalid XZ integer")
    }
    fn zeros(&mut self,n:usize)->Result<()> {
        if self.take(n)?.iter().any(|b|*b!=0){Err("nonzero XZ padding")}else{Ok(())}
    }
}
const fn crc32_table()->[u32;256] {
    let mut t=[0u32;256];let mut i=0;
    while i<256 {let mut c=i as u32;let mut j=0;while j<8{c=if c&1!=0{(c>>1)^0xedb88320}else{c>>1};j+=1}t[i]=c;i+=1}t
}
const fn crc64_table()->[u64;256] {
    let mut t=[0u64;256];let mut i=0;
    while i<256 {let mut c=i as u64;let mut j=0;while j<8{c=if c&1!=0{(c>>1)^0xc96c5795d7870f42}else{c>>1};j+=1}t[i]=c;i+=1}t
}
const C32:[u32;256]=crc32_table();
const C64:[u64;256]=crc64_table();
fn crc32(s:&[u8])->u32 {let mut c=!0u32;for &b in s {c=(c>>8)^C32[((c as u8)^b) as usize]}!c}
fn crc64(s:&[u8])->u64 {let mut c=!0u64;for &b in s {c=(c>>8)^C64[((c as u8)^b) as usize]}!c}
fn check32(s:&[u8],got:&[u8])->Result<()> {
    if crc32(s).to_le_bytes()==got {Ok(())}else{Err("XZ CRC32 mismatch")}
}

struct Range<'a>{r:Reader<'a>,range:u32,code:u32}
impl<'a> Range<'a>{
    fn new(data:&'a[u8])->Result<Self>{
        let mut r=Reader::new(data);
        if r.byte()?!=0{return Err("invalid LZMA range prefix")}
        let code=u32::from_be_bytes(r.take(4)?.try_into().unwrap());
        if code==u32::MAX{return Err("invalid LZMA range code")}
        Ok(Self{r,range:u32::MAX,code})
    }
    fn normalize(&mut self)->Result<()> {
        if self.range<1<<24 {self.range<<=8;self.code=(self.code<<8)|u32::from(self.r.byte()?);}
        if self.code>=self.range{return Err("invalid LZMA range code")}
        Ok(())
    }
    fn bit(&mut self,p:&mut u16)->Result<usize>{
        let bound=(self.range>>11)*u32::from(*p);
        let b=if self.code<bound {
            self.range=bound;*p+=(2048-*p)>>5;0
        }else{
            self.range-=bound;self.code-=bound;*p-=*p>>5;1
        };
        self.normalize()?;Ok(b)
    }
    fn direct(&mut self,n:usize)->Result<usize>{
        let mut value=0;
        for _ in 0..n {self.range>>=1;let b=if self.code>=self.range{self.code-=self.range;1}else{0};value=(value<<1)|b;self.normalize()?;}
        Ok(value)
    }
    fn tree(&mut self,p:&mut[u16],n:usize)->Result<usize>{
        let mut node=1;for _ in 0..n {node=node*2+self.bit(&mut p[node])?;}Ok(node-(1<<n))
    }
    fn rev_tree(&mut self,p:&mut[u16],n:usize)->Result<usize>{
        let mut node=1;let mut v=0;for i in 0..n {let b=self.bit(&mut p[node])?;node=node*2+b;v|=b<<i;}Ok(v)
    }
    fn finish(&self)->Result<()> {
        if self.code==0&&self.r.p==self.r.data.len(){Ok(())}else{Err("LZMA range chunk size or end mismatch")}
    }
}
struct Length {choice:[u16;2],low:[[u16;8];16],mid:[[u16;8];16],high:[u16;256]}
impl Length {
    fn new()->Self{ Self{choice:[INIT;2],low:[[INIT;8];16],mid:[[INIT;8];16],high:[INIT;256]} }
    fn read(&mut self,rc:&mut Range,ps:usize)->Result<usize>{
        if rc.bit(&mut self.choice[0])?==0{Ok(rc.tree(&mut self.low[ps],3)?+2)}
        else if rc.bit(&mut self.choice[1])?==0{Ok(rc.tree(&mut self.mid[ps],3)?+10)}
        else{Ok(rc.tree(&mut self.high,8)?+18)}
    }
}
struct Model {
    lc:usize,lp:usize,pb:usize,state:usize,rep:[usize;4],
    is_match:[[u16;16];12],is_rep:[u16;12],rep0:[u16;12],rep1:[u16;12],rep2:[u16;12],rep0_long:[[u16;16];12],
    len:Length,rep_len:Length,slot:[[u16;64];4],special:[[u16;32];10],align:[u16;16],literals:Vec<u16>
}
impl Model {
    fn new(prop:u8)->Result<Self>{
        if prop>=225{return Err("invalid LZMA properties")}
        let lc=usize::from(prop%9);let rest=prop/9;let lp=usize::from(rest%5);let pb=usize::from(rest/5);
        if lc+lp>4{return Err("unsupported LZMA literal properties")}
        Ok(Self{lc,lp,pb,state:0,rep:[0;4],
            is_match:[[INIT;16];12],is_rep:[INIT;12],rep0:[INIT;12],rep1:[INIT;12],rep2:[INIT;12],rep0_long:[[INIT;16];12],
            len:Length::new(),rep_len:Length::new(),slot:[[INIT;64];4],special:[[INIT;32];10],align:[INIT;16],literals:vec![INIT;0x300<<(lc+lp)]})
    }
    fn prev(out:&[u8],base:usize,dist:usize,window:u64)->Result<u8>{
        let offset=dist.checked_add(1).ok_or("invalid LZMA distance")?;
        if offset>out.len()-base || offset as u64>window{return Err("LZMA distance beyond dictionary")}
        Ok(out[out.len()-offset])
    }
    fn distance(&mut self,rc:&mut Range,len:usize)->Result<usize>{
        let slot=rc.tree(&mut self.slot[(len-2).min(3)],6)?;
        if slot<4{return Ok(slot)}
        let bits=(slot>>1)-1;
        let base=(2|(slot&1))<<bits;
        let extra=if slot<14{rc.rev_tree(&mut self.special[slot-4],bits)?}
        else{(rc.direct(bits-4)?<<4)|rc.rev_tree(&mut self.align,4)?};
        let dist=base|extra;
        if dist==u32::MAX as usize{return Err("unexpected LZMA end marker")}
        Ok(dist)
    }
    fn literal(&mut self,rc:&mut Range,out:&[u8],base:usize,window:u64)->Result<u8>{
        let pos=out.len()-base;
        let prev=if pos==0{0}else{usize::from(out[out.len()-1])};
        let ctx=((pos&((1<<self.lp)-1))<<self.lc)|(prev>>(8-self.lc));
        let p=&mut self.literals[ctx*0x300..(ctx+1)*0x300];
        let mut symbol=1;
        if self.state>=7 {
            let mut matching=usize::from(Self::prev(out,base,self.rep[0],window)?);
            loop {
                let bmatch=(matching>>7)&1;matching<<=1;
                let b=rc.bit(&mut p[((1+bmatch)<<8)+symbol])?;
                symbol=(symbol<<1)|b;
                if b!=bmatch||symbol>=0x100{break}
            }
        }
        while symbol<0x100 {symbol=(symbol<<1)|rc.bit(&mut p[symbol])?;}
        Ok((symbol-0x100) as u8)
    }
    fn chunk(&mut self,wire:&[u8],size:usize,out:&mut Vec<u8>,base:usize,window:u64)->Result<()>{
        if size>MAX_OUTPUT-out.len(){return Err("XZ output exceeds 4194304 bytes")}
        let end=out.len()+size;let mut rc=Range::new(wire)?;
        while out.len()<end {
            let ps=(out.len()-base)&((1<<self.pb)-1);
            let st=self.state;
            if rc.bit(&mut self.is_match[st][ps])?==0 {
                let b=self.literal(&mut rc,out,base,window)?;
                out.push(b);
                self.state=if st<4{0}else if st<10{st-3}else{st-6};
                continue
            }
            let len;
            if rc.bit(&mut self.is_rep[st])?!=0 {
                if rc.bit(&mut self.rep0[st])?==0 {
                    if rc.bit(&mut self.rep0_long[st][ps])?==0 {
                        self.state=if st<7{9}else{11};
                        out.push(Self::prev(out,base,self.rep[0],window)?);continue
                    }
                } else {
                    let dist;
                    if rc.bit(&mut self.rep1[st])?==0{dist=self.rep[1]}
                    else {
                        if rc.bit(&mut self.rep2[st])?==0{dist=self.rep[2]}
                        else{dist=self.rep[3];self.rep[3]=self.rep[2];}
                        self.rep[2]=self.rep[1];
                    }
                    self.rep[1]=self.rep[0];self.rep[0]=dist;
                }
                len=self.rep_len.read(&mut rc,ps)?;
                self.state=if st<7{8}else{11};
            }else{
                len=self.len.read(&mut rc,ps)?;
                let dist=self.distance(&mut rc,len)?;
                self.rep=[dist,self.rep[0],self.rep[1],self.rep[2]];
                self.state=if st<7{7}else{10};
            }
            if len>end-out.len(){return Err("LZMA match exceeds declared chunk size")}
            for _ in 0..len{out.push(Self::prev(out,base,self.rep[0],window)?);}
        }
        rc.finish()
    }
}
fn lzma2(r:&mut Reader,out:&mut Vec<u8>,window:u64,chunks:&mut usize)->Result<()>{
    let mut base=out.len();
    let mut need_dict=true;
    let mut need_props=true;
    let mut need_state=true;
    let mut prop=0;
    let mut model=None;
    loop {
        let control=r.byte()?;
        if control==0{return Ok(())}
        if *chunks==MAX_CHUNKS{return Err("too many LZMA2 chunks")}
        *chunks+=1;
        if control<=2 {
            if control==1{base=out.len();need_dict=false;need_props=true;}
            if need_dict{return Err("missing LZMA2 dictionary reset")}
            let len=r.u16be()?+1;
            if len>MAX_OUTPUT-out.len(){return Err("XZ output exceeds 4194304 bytes")}
            out.extend_from_slice(r.take(len)?);need_state=true;continue
        }
        if control<128{return Err("invalid LZMA2 control byte")}
        if control>=0xe0{base=out.len();need_dict=false;need_props=true}
        if need_dict{return Err("missing LZMA2 dictionary reset")}
        let size=(usize::from(control&31)<<16 | r.u16be()?)+1;
        let packed=r.u16be()?+1;
        if control>=0xc0 {prop=r.byte()?;need_props=false}
        if need_props{return Err("missing LZMA2 properties")}
        if control>=0xa0 {model=Some(Model::new(prop)?);need_state=false}
        if need_state{return Err("missing LZMA2 state reset")}
        model.as_mut().ok_or("missing LZMA2 model")?.chunk(r.take(packed)?,size,out,base,window)?;
    }
}
pub(super) fn decode(wire:&[u8])->Result<Vec<u8>> {
    if wire.len()>MAX_INPUT{return Err("XZ input exceeds 4300000 bytes")}
    let mut r=Reader::new(wire);
    if r.take(6)?!=b"\xfd7zXZ\x00"{return Err("invalid XZ header")}
    let flags=r.take(2)?;
    if flags[0]!=0||!matches!(flags[1],0|1|4){return Err("unsupported XZ stream flags")}
    let check_len=match flags[1]{0=>0,1=>4,_=>8};
    check32(flags,r.take(4)?)?;
    let mut records=Vec::new();
    let mut chunks=0;
    let mut out=Vec::new();
    while r.data.get(r.p)!=Some(&0) {
        if records.len()==MAX_BLOCKS{return Err("too many XZ blocks")}
        let start=r.p;
        let header_len=(usize::from(r.byte()?)+1)*4;
        if header_len<8{return Err("invalid XZ block header size")}
        let rest=r.take(header_len-1)?;
        check32(&wire[start..start+header_len-4],&rest[rest.len()-4..])?;
        let mut h=Reader::new(&rest[..rest.len()-4]);
        let bf=h.byte()?;
        if bf&0x3f!=0{return Err("unsupported XZ block filters or flags")}
        let declared_c=if bf&0x40!=0{Some(h.vli()?)}else{None};
        let declared_u=if bf&0x80!=0{Some(h.vli()?)}else{None};
        if h.vli()?!=0x21||h.vli()?!=1{return Err("unsupported XZ filter")}
        let dp=h.byte()?;
        if dp>40{return Err("invalid LZMA2 dictionary property")}
        let window=if dp==40{u64::from(u32::MAX)}else{(2+u64::from(dp&1))<<(u32::from(dp)/2+11)};
        h.zeros(h.data.len()-h.p)?;
        if declared_c.is_some_and(|x|x==0||x>r.data.len()-r.p){return Err("invalid declared XZ compressed size")}
        if declared_u.is_some_and(|x|x>MAX_OUTPUT-out.len()){return Err("XZ output exceeds 4194304 bytes")}
        let compressed_start=r.p;let output_start=out.len();
        lzma2(&mut r,&mut out,window,&mut chunks)?;
        let c=r.p-compressed_start;let u=out.len()-output_start;
        if declared_c.is_some_and(|x|x!=c)||declared_u.is_some_and(|x|x!=u){return Err("XZ declared block size mismatch")}
        r.zeros((4-c%4)%4)?;
        let check=r.take(check_len)?;
        match check_len{0=>{},4=>check32(&out[output_start..],check)?,8=>if crc64(&out[output_start..]).to_le_bytes()!=check{return Err("XZ CRC64 mismatch")},_=>unreachable!()}
        records.push((header_len+c+check_len,u));
    }
    let index_start=r.p;
    if r.byte()?!=0{return Err("invalid XZ index indicator")}
    if r.vli()?!=records.len(){return Err("XZ index record count mismatch")}
    for (a,b) in records {
        if r.vli()?!=a||r.vli()?!=b{return Err("XZ index record mismatch")}
    }
    r.zeros((4-(r.p-index_start)%4)%4)?;
    let index_end=r.p;
    check32(&wire[index_start..index_end],r.take(4)?)?;
    let index_size=r.p-index_start;
    let footer=r.take(12)?;
    check32(&footer[4..10],&footer[..4])?;
    if footer[10..]!=*b"YZ"||&footer[8..10]!=flags{return Err("XZ footer mismatch")}
    let backward=u32::from_le_bytes(footer[4..8].try_into().unwrap()) as u64;
    if (backward+1)*4!=index_size as u64{return Err("XZ backward size mismatch")}
    if r.p!=wire.len(){return Err("trailing bytes after XZ stream")}
    Ok(out)
}
pub fn decompress(data:Bytes,pos:Pos)->Bytes{
    Bytes::from_vec(decode(data.as_slice()).unwrap_or_else(|e|fail(pos,&format!("lzma.decompress: {e}"))))
}
