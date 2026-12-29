// Bounded ordinary HTTPS URI and GET model projections. No network or transport.
use crate::py_rt::{fail, Pos};
use crate::py_bytes::Bytes;

#[derive(Clone,Copy,Debug)] pub enum Field { Method, Scheme, Host, Port, Target, OriginScheme, OriginHost, OriginPort, WireBytes }
#[derive(Debug,PartialEq,Eq)] pub enum Value { ByteString(Vec<u8>), Int(i128), None }
pub struct Url { host: String, port: Option<u16>, target: String }

fn valid_component(s: &str, query: bool) -> bool {
    let bs=s.as_bytes();let mut i=0;
    while i<bs.len() {
        let c=bs[i];
        if c==b'%' {
            if i+2>=bs.len() || !bs[i+1].is_ascii_hexdigit() || !bs[i+2].is_ascii_hexdigit(){return false}
            i+=3;
        } else {
            if !(c.is_ascii_alphanumeric() || b"-._~!$&'()*+,;=:@/".contains(&c) || query&&c==b'?'){return false}
            i+=1;
        }
    }
    true
}
pub fn parse(input:&str)->Option<Url>{
    if input.len()>2048 || !input.is_ascii() || !input.get(..8)?.eq_ignore_ascii_case("https://"){return None}
    let rest=&input[8..];
    let (main,fragment)=rest.split_once('#').unwrap_or((rest,""));
    let (main,query)=main.split_once('?').unwrap_or((main,""));
    let (authority,path)=match main.find('/') {Some(i)=>(&main[..i],&main[i..]),None=>(main,"")};
    let (host,port)=match authority.split_once(':'){
        Some((h,p))=>{
            if p.is_empty() || p.len()>8 || !p.bytes().all(|b|b.is_ascii_digit()){return None}
            (h,Some(p.parse::<u16>().ok()?))
        },
        None=>(authority,None)
    };
    if host.len()>253{return None}
    let labels:Vec<_>=host.split('.').collect();
    if labels.len()<2 || !labels.last()?.as_bytes().first()?.is_ascii_alphabetic(){return None}
    for l in labels {
        let b=l.as_bytes();
        if b.len()>63 || !b.first()?.is_ascii_alphanumeric() || !b.last()?.is_ascii_alphanumeric()
            || !b.iter().all(|c|c.is_ascii_alphanumeric() || *c==b'-')
            || l.get(..4).is_some_and(|s|s.eq_ignore_ascii_case("xn--")){return None}
    }
    if !valid_component(path,false)||!valid_component(query,true)||!valid_component(fragment,true){return None}
    // urlparse removes semicolon params only from the last path segment.
    // It neither resolves dot segments nor normalizes percent escapes.
    let last=path.rfind('/').map_or(0,|i|i+1);
    let path=match path[last..].find(';'){Some(i)=>&path[..last+i],None=>path};
    let mut target=if path.is_empty(){String::from("/")}else{path.to_owned()};
    if !query.is_empty(){target.push('?');target.push_str(query);}
    Some(Url{host:host.to_ascii_lowercase(),port,target})
}
impl Url {
    fn wire(&self)->Vec<u8>{
        let mut result=String::from("https://");
        result.push_str(&self.host);
        if let Some(port)=self.port{result.push(':');result.push_str(&port.to_string());}
        result.push_str(&self.target);
        result.into_bytes()
    }
    pub fn projection(&self,field:Field)->Value{
        match field {
            Field::Method=>Value::ByteString(b"GET".to_vec()),
            Field::Scheme|Field::OriginScheme=>Value::ByteString(b"https".to_vec()),
            Field::Host|Field::OriginHost=>Value::ByteString(self.host.as_bytes().to_vec()),
            Field::Port=>self.port.map(|p|Value::Int(i128::from(p))).unwrap_or(Value::None),
            Field::Target=>Value::ByteString(self.target.as_bytes().to_vec()),
            Field::OriginPort=>Value::Int(i128::from(self.port.filter(|p|*p!=0).unwrap_or(443))),
            Field::WireBytes=>Value::ByteString(self.wire()),
        }
    }
}
fn checked(input:&str,field:Field,pos:Pos)->Value{
    parse(input).unwrap_or_else(||fail(pos,"httpcore requires a bounded ordinary HTTPS URL")).projection(field)
}
pub fn project_bytes(input:&str,field:Field,pos:Pos)->Bytes{
    match checked(input,field,pos){Value::ByteString(b)=>Bytes::from_slice(&b),_=>fail(pos,"httpcore field is not bytes")}
}
pub fn project_int(input:&str,field:Field,pos:Pos)->i128{
    match checked(input,field,pos){Value::Int(p)=>p,_=>fail(pos,"httpcore field is not int")}
}
pub fn project_none(input:&str,field:Field,pos:Pos){
    if checked(input,field,pos)!=Value::None {fail(pos,"httpcore field is not None")}
}
