// Spherical geopy great_circle distance, bounded two-dimensional literal points.
use crate::py_rt::{fail, Pos};
const R_KM:f64=6371.009;
const DEG:f64=std::f64::consts::PI/180.0;
fn norm(x:f64)->f64{if x==0.0 {0.0}else{x}}
pub fn distance(lat1:f64,lon1:f64,lat2:f64,lon2:f64,meters:bool,pos:Pos)->f64{
    if ![lat1,lon1,lat2,lon2].iter().all(|v|v.is_finite())
        || lat1.abs()>90.0 || lat2.abs()>90.0 || lon1.abs()>180.0 || lon2.abs()>180.0 {
        fail(pos,"geopy requires finite latitude +/-90 and longitude +/-180");
    }
    let a=norm(lat1)*DEG;let b=norm(lat2)*DEG;
    let d=norm(lon2)*DEG-norm(lon1)*DEG;
    let sa=a.sin();let ca=a.cos();let sb=b.sin();let cb=b.cos();
    let sd=d.sin();let cd=d.cos();
    let x=cb*sd;let y=ca*sb-sa*cb*cd;
    let angle=(x*x+y*y).sqrt().atan2(sa*sb+ca*cb*cd);
    let km=R_KM*angle;
    if meters{km*1000.0}else{km}
}
