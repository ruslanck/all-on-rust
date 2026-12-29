// Local static FastAPI GET /hello profile, no network or dynamic Python.
use super::py_bytes::Bytes;
use super::py_rt::{fail,Pos};
use std::future::Future;
#[derive(Clone,Debug)]
pub enum Scalar<'a>{Text(&'a str),Int(i64),Bool(bool),Null}
fn quote(out:&mut String,s:&str){
    out.push('"');
    for c in s.chars(){
        match c{
            '"' => out.push_str("\\\""), '\\' => out.push_str("\\\\"), '\u{8}'=>out.push_str("\\b"),
            '\u{c}'=>out.push_str("\\f"), '\n'=>out.push_str("\\n"), '\r'=>out.push_str("\\r"), '\t'=>out.push_str("\\t"),
            c if c<' '=>{use std::fmt::Write;write!(out,"\\u{:04x}",c as u32).unwrap();},
            c=>out.push(c),
        }
    }
    out.push('"');
}
pub fn encode(fields:&[(&str,Scalar<'_>)],pos:Pos)->Bytes{
    if fields.len()>32 {fail(pos,"ValueError: FastAPI requires at most 32 fields");}
    let mut total=0usize;let mut keys=std::collections::HashSet::new();let mut out=String::from("{");let mut emitted=false;
    for (k,v) in fields.iter(){
        if k.len()>256 || !keys.insert(*k) {fail(pos,"ValueError: FastAPI requires unique keys of at most 256 UTF-8 bytes");}
        total+=k.len();
        let mut encoded=String::new();
        match v {
            Scalar::Text(s)=>{if s.len()>4096 {fail(pos,"ValueError: FastAPI string exceeds 4096 UTF-8 bytes");} total+=s.len();quote(&mut encoded,s);},
            Scalar::Int(n)=>encoded.push_str(&n.to_string()),
            Scalar::Bool(n)=>encoded.push_str(if *n{"true"}else{"false"}),
            Scalar::Null=>encoded.push_str("null"),
        }
        // FastAPI jsonable_encoder defaults sqlalchemy_safe=True: filter only case-sensitive _sa prefix.
        if k.starts_with("_sa"){continue;}
        if emitted{out.push(',');}emitted=true;quote(&mut out,k);out.push(':');out.push_str(&encoded);
    }
    if total>8192{fail(pos,"ValueError: FastAPI aggregate text exceeds 8192 UTF-8 bytes");}
    out.push('}');Bytes::from_vec(out.into_bytes())
}
#[derive(Clone,PartialEq,Eq)]
pub enum Event{Start{status:u16,headers:Vec<(Bytes,Bytes)>},Body{body:Bytes}}
impl Event{
    pub fn text(&self)->String{match self{
        Self::Start{status,headers}=>format!("{{'type': 'http.response.start', 'status': {}, 'headers': [{}]}}",status,headers.iter().map(|(k,v)|format!("({}, {})",k.text(),v.text())).collect::<Vec<_>>().join(", ")),
        Self::Body{body}=>format!("{{'type': 'http.response.body', 'body': {}}}",body.text()),
    }}
}
pub struct App;
impl App{
    pub fn new()->Self{Self}
    pub async fn dispatch<H,HF,R,RF,S,SF>(&self,method:&str,path:&str,handler:H,_receive:R,mut send:S,pos:Pos)
    where H:FnOnce()->HF, HF:Future<Output=Bytes>,R:FnMut()->RF,RF:Future<Output=()>,S:FnMut(Event)->SF,SF:Future<Output=()>{
        if method!="GET"||path!="/hello"{fail(pos,"ValueError: FastAPI supports only local GET /hello");}
        let body=handler().await;
        let headers=vec![(Bytes::from_slice(b"content-length"),Bytes::from_slice(body.len().to_string().as_bytes())),(Bytes::from_slice(b"content-type"),Bytes::from_slice(b"application/json"))];
        send(Event::Start{status:200,headers}).await;send(Event::Body{body}).await;
    }
}
