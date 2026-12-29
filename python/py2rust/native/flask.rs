// Bounded local Flask GET route registration and test client, no HTTP server.
use super::py_rt::{fail,Pos};
fn path_ok(path:&str)->bool {
    if path=="/" {return true;}
    let b=path.as_bytes();
    b.len()>=2 && b.len()<=64 && b[0]==b'/' && b[1].is_ascii_alphanumeric()
        && b[2..].iter().all(|c|c.is_ascii_alphanumeric() || *c==b'_' || *c==b'-') && path!="/static"
}
pub struct LocalApp {routes:Vec<(String,fn()->&'static str)>}
impl LocalApp {
    pub fn new()->Self {Self{routes:Vec::new()}}
    pub fn register_get(&mut self,path:&str,handler:fn()->&'static str,pos:Pos) {
        if !path_ok(path) {fail(pos,"ValueError: Flask requires a bounded simple GET route");}
        if self.routes.len()>=8 || self.routes.iter().any(|(p,_)|p==path) {
            fail(pos,"ValueError: Flask requires 1..8 distinct routes");
        }
        self.routes.push((path.to_owned(),handler));
    }
    pub fn test_client(&self,pos:Pos)->TestClient<'_> {
        if self.routes.is_empty(){fail(pos,"ValueError: Flask test client requires a registered route");}
        TestClient{routes:&self.routes}
    }
}
pub struct TestClient<'a> {routes:&'a [(String,fn()->&'static str)]}
impl TestClient<'_> {
    pub fn get(&self,path:&str,pos:Pos)->Response {
        if !path_ok(path){fail(pos,"ValueError: Flask requires a bounded simple GET route");}
        match self.routes.iter().find(|(p,_)|p==path) {
            Some((_,handler))=>Response::from_text(handler(),pos),
            None=>fail(pos,"ValueError: Flask test client requires an existing registered GET route"),
        }
    }
}
pub struct Response {body:String,content_length:String}
impl Response {
    pub fn from_text(body:&str,pos:Pos)->Self {
        if body.len()>65536{fail(pos,"ValueError: Flask UTF-8 body exceeds 65536 bytes");}
        Self{body:body.to_owned(),content_length:body.len().to_string()}
    }
    pub fn status_code(&self)->u16{200}
    pub fn status(&self)->&str{"200 OK"}
    pub fn header(&self,name:&str,pos:Pos)->&str {
        if name.eq_ignore_ascii_case("Content-Type") {"text/html; charset=utf-8"}
        else if name.eq_ignore_ascii_case("Content-Length") {&self.content_length}
        else{fail(pos,"ValueError: Flask supports only Content-Type and Content-Length response headers")}
    }
    pub fn get_data_as_text(&self)->&str{&self.body}
}
