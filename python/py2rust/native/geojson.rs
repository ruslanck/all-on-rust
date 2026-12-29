// Canonical default geojson.dumps Feature(Point integer lon/lat, one ASCII name).
use crate::py_rt::{fail, Pos};
const START: &str = "{\"type\": \"Feature\", \"geometry\": {\"type\": \"Point\", \"coordinates\": [";
const MID: &str = "]}, \"properties\": {\"name\": \"";
const END: &str = "\"}}";
fn safe(x:i128, y:i128, name:&str)->bool {
    (-180..=180).contains(&x) && (-90..=90).contains(&y)
      && name.len()<=64 && name.bytes().all(|b| (32..=126).contains(&b) && b!=b'"' && b!=b'\\')
}
pub fn dumps(x:i128,y:i128,name:&str,pos:Pos)->String{
    if !safe(x,y,name){fail(pos,"geojson unsupported Feature profile");}
    format!("{START}{x}, {y}{MID}{name}{END}")
}
struct Feature { x:i128, y:i128, name:String }
fn parse(s:&str)->Option<Feature>{
    if s.len()>256 { return None; }
    let body=s.strip_prefix(START)?.strip_suffix(END)?;
    let (coords,name)=body.split_once(MID)?;
    let (x,y)=coords.split_once(", ")?;
    let a=x.parse::<i128>().ok()?; let b=y.parse::<i128>().ok()?;
    if x!=a.to_string() || y!=b.to_string() || !safe(a,b,name) { return None; }
    Some(Feature{x:a,y:b,name:name.to_string()})
}
fn loads(s:String,pos:Pos)->Feature{
    parse(&s).unwrap_or_else(||fail(pos,"geojson loads requires canonical bounded Feature JSON"))
}
pub fn coordinate(s:String,index:usize,pos:Pos)->i128{
    let f=loads(s,pos);match index{0=>f.x,1=>f.y,_=>fail(pos,"geojson coordinate index")}
}
pub fn project(s:String,key:&str,pos:Pos)->String{
    let f=loads(s,pos);match key{"name"=>f.name,"type"=>"Feature".to_owned(),"geometry-type"=>"Point".to_owned(),_=>fail(pos,"geojson projection")}
}
