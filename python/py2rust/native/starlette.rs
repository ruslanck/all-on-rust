// Bounded local HTTP ASGI plain-text response; never uses a network or server.
use super::py_bytes::Bytes;
use super::py_rt::{fail,Pos};
use std::future::Future;
const CONTENT_TYPE:&[u8]=b"text/plain; charset=utf-8";
#[derive(Clone,PartialEq,Eq)]
pub enum Event {
    Start {status:u16,headers:Vec<(Bytes,Bytes)>},
    Body {body:Bytes},
}
impl Event {
    pub fn text(&self)->String {
        match self {
            Self::Start{status,headers}=>{
                let repr=headers.iter().map(|(key,value)|format!("({}, {})",key.text(),value.text())).collect::<Vec<_>>().join(", ");
                format!("{{'type': 'http.response.start', 'status': {}, 'headers': [{}]}}",status,repr)
            },
            Self::Body{body}=>format!("{{'type': 'http.response.body', 'body': {}}}",body.text()),
        }
    }
}
pub struct PlainTextResponse {status:u16,body:Bytes,headers:Vec<(Bytes,Bytes)>}
impl PlainTextResponse {
    pub fn new(content:&str,status:i128,pos:Pos)->Self {
        if content.len()>65536 || !(100..=599).contains(&status) {
            fail(pos,"ValueError: Starlette response outside supported text/status bounds");
        }
        let status=status as u16;
        let body=Bytes::from_slice(content.as_bytes());
        let mut headers=Vec::with_capacity(2);
        if status>=200 && status!=204 && status!=304 {
            headers.push((Bytes::from_slice(b"content-length"),Bytes::from_slice(content.len().to_string().as_bytes())));
        }
        headers.push((Bytes::from_slice(b"content-type"),Bytes::from_slice(CONTENT_TYPE)));
        Self{status,body,headers}
    }
    pub async fn dispatch<R,RF,S,SF>(&self,_receive:R,mut send:S)
    where R:FnMut()->RF, RF:Future<Output=()>, S:FnMut(Event)->SF, SF:Future<Output=()> {
        // PlainTextResponse's HTTP path does not call receive; await each event before the next.
        send(Event::Start{status:self.status,headers:self.headers.clone()}).await;
        send(Event::Body{body:self.body.clone()}).await;
    }
}
