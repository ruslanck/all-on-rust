// Original bounded Zarr v3 root array store; native profile.
// Format: https://zarr-specs.readthedocs.io/en/latest/v3/core/index.html
// Only regular one-dimensional chunks, little-endian bytes codec, int32,
// zero fill and omission, root metadata; no IO/compression/external runtime.
use std::{cell::RefCell,collections::BTreeMap,rc::Rc};
use super::py_rt::{fail,Pos};
pub type Entries=BTreeMap<String,Vec<u8>>;
const LIMIT:usize=256;

fn bounds(n:usize,c:usize)->bool{n<=LIMIT && (1..=LIMIT).contains(&c)}
pub fn metadata(n:usize,c:usize)->Option<Vec<u8>>{
    if !bounds(n,c){return None;}
    // Independently chosen canonical profile: match exact pinned JSON whitespace.
    let mut m=String::from("{\n  \"shape\": [\n    ");
    m.push_str(&n.to_string());
    m.push_str("\n  ],\n  \"data_type\": \"int32\",\n  \"chunk_grid\": {\n    \"name\": \"regular\",\n    \"configuration\": {\n      \"chunk_shape\": [\n        ");
    m.push_str(&c.to_string());
    m.push_str("\n      ]\n    }\n  },\n  \"chunk_key_encoding\": {\n    \"name\": \"default\",\n    \"configuration\": {\n      \"separator\": \"/\"\n    }\n  },\n  \"fill_value\": 0,\n  \"codecs\": [\n    {\n      \"name\": \"bytes\",\n      \"configuration\": {\n        \"endian\": \"little\"\n      }\n    }\n  ],\n  \"attributes\": {},\n  \"zarr_format\": 3,\n  \"node_type\": \"array\",\n  \"storage_transformers\": []\n}");
    Some(m.into_bytes())
}
fn read_number(m:&[u8],prefix:&[u8])->Option<usize>{
    let at=m.windows(prefix.len()).position(|w|w==prefix)?+prefix.len();
    let tail=m.get(at..)?; let end=tail.iter().position(|b|!b.is_ascii_digit())?;
    if end==0 || end>3 || (end>1 && tail[0]==b'0'){return None;}
    std::str::from_utf8(&tail[..end]).ok()?.parse().ok()
}
pub fn parse_metadata(m:&[u8])->Option<(usize,usize)>{
    if !(499..=503).contains(&m.len()){return None;}
    let n=read_number(m,b"\"shape\": [\n    ")?;
    let c=read_number(m,b"\"chunk_shape\": [\n        ")?;
    if metadata(n,c)?.as_slice()!=m{return None;}
    Some((n,c))
}
pub fn encode(n:usize,c:usize,values:&[i128])->Option<Entries>{
    if !bounds(n,c)||values.len()!=n||values.iter().any(|&x|i32::try_from(x).is_err()){return None;}
    let mut d=Entries::new(); d.insert("zarr.json".into(),metadata(n,c)?);
    for (idx,vals) in values.chunks(c).enumerate(){
        if vals.iter().all(|&x|x==0){continue;}
        let mut bytes=Vec::with_capacity(c*4);
        for &v in vals{bytes.extend_from_slice(&(v as i32).to_le_bytes());}
        bytes.resize(c*4,0);d.insert(format!("c/{idx}"),bytes);
    }
    Some(d)
}
pub fn decode(d:&Entries)->Option<(usize,usize,Vec<i32>)>{
    let(n,c)=parse_metadata(d.get("zarr.json")?)?;
    let count=(n+c-1)/c;
    if d.len()>count+1{return None;}
    let mut out=Vec::with_capacity(n);let mut recognized=1;
    for start in (0..n).step_by(c){
        let used=c.min(n-start);
        let key=format!("c/{}",start/c);
        if let Some(raw)=d.get(&key){
            recognized+=1;
            if raw.len()!=c*4||raw[used*4..].iter().any(|&b|b!=0)||raw[..used*4].iter().all(|&b|b==0){return None;}
            out.extend(raw[..used*4].chunks_exact(4).map(|p|i32::from_le_bytes([p[0],p[1],p[2],p[3]])));
        }else{out.resize(out.len()+used,0);}
    }
    if recognized!=d.len()||out.len()!=n{return None;}
    Some((n,c,out))
}
#[derive(Clone)] pub struct MemoryStore(Rc<RefCell<Entries>>);
impl MemoryStore{
    pub fn new()->Self{Self(Rc::new(RefCell::new(Entries::new())))}
    pub fn zeros(&self,n:usize,c:usize,pos:Pos)->Array{
        if !bounds(n,c)||!self.0.borrow().is_empty(){fail(pos,"zarr: invalid empty canonical memory store");}
        let e=encode(n,c,&vec![0;n]).unwrap_or_else(||fail(pos,"zarr: invalid canonical array dimensions"));
        *self.0.borrow_mut()=e;Array{store:self.clone(),read_only:false}
    }
    pub fn open_read(&self,pos:Pos)->Array{
        if decode(&self.0.borrow()).is_none(){fail(pos,"zarr: invalid canonical memory store");}
        Array{store:self.clone(),read_only:true}
    }
}
#[derive(Clone)] pub struct Array{store:MemoryStore,read_only:bool}
impl Array{
    pub fn write_full(&self,values:&[i128],pos:Pos){
        if self.read_only{fail(pos,"ValueError: store was opened in read-only mode and does not support writing");}
        let (n,c,_)=decode(&self.store.0.borrow()).unwrap_or_else(||fail(pos,"zarr: invalid canonical memory store"));
        let e=encode(n,c,values).unwrap_or_else(||fail(pos,"zarr: input outside bounded int32 array subset"));
        *self.store.0.borrow_mut()=e;
    }
    pub fn read_full(&self,pos:Pos)->Vec<i32>{decode(&self.store.0.borrow()).unwrap_or_else(||fail(pos,"zarr: invalid canonical memory store")).2}
    pub fn bytes_stored(&self,pos:Pos)->usize{
        let e=self.store.0.borrow();if decode(&e).is_none(){fail(pos,"zarr: invalid canonical memory store");}
        e.values().map(|b|b.len()).sum()
    }
    pub fn chunks_initialized(&self,pos:Pos)->usize{
        let e=self.store.0.borrow(); if decode(&e).is_none(){fail(pos,"zarr: invalid canonical memory store");}
        e.len()-1
    }
    pub fn snapshot(&self)->Entries{self.store.0.borrow().clone()}
}
pub fn list_text(values:&[i32])->String{format!("[{}]",values.iter().map(|n|n.to_string()).collect::<Vec<_>>().join(", "))}
