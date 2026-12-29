// Canonical in-memory POINT shapefile subset: SHP + SHX + one-field DBF.
use crate::py_rt::{fail, Pos};
const MAX: usize = 64;
const BAD: &str = "shapefile subset: invalid or unsupported canonical POINT SHP/SHX/DBF";

fn be32(b:&[u8],p:usize)->Option<u32>{Some(u32::from_be_bytes(b.get(p..p+4)?.try_into().ok()?))}
fn le32(b:&[u8],p:usize)->Option<u32>{Some(u32::from_le_bytes(b.get(p..p+4)?.try_into().ok()?))}
fn f64le(b:&[u8],p:usize)->Option<f64>{Some(f64::from_bits(u64::from_le_bytes(b.get(p..p+8)?.try_into().ok()?)))}
fn zero(b:&[u8])->bool{b.iter().all(|x|*x==0)}
fn header(b:&[u8])->Option<[f64;4]>{
    if b.len()<100 || be32(b,0)?!=9994 || !zero(&b[4..24]) ||
       be32(b,24)? as usize != b.len()/2 || b.len()%2!=0 ||
       le32(b,28)?!=1000 || le32(b,32)?!=1 || !zero(&b[68..100]) {return None;}
    Some([f64le(b,36)?, f64le(b,44)?, f64le(b,52)?, f64le(b,60)?])
}
fn date_ok(y:u8,m:u8,d:u8)->bool{
    let y=1900+u32::from(y);
    let leap=y%4==0&&(y%100!=0||y%400==0);
    let days=match m {1|3|5|7|8|10|12=>31,4|6|9|11=>30,2=>if leap{29}else{28},_=>0};
    d>=1 && d<=days
}
fn dbf_ok(b:&[u8],n:usize)->bool{
    if b.len()!=66+5*n || b[0]!=3 || !date_ok(b[1],b[2],b[3]) ||
       le32(b,4)!=Some(n as u32) || b[8..12]!=[65,0,5,0] ||
       !zero(&b[12..32]) || &b[32..34]!=b"id" || !zero(&b[34..43]) ||
       b[43]!=b'N' || !zero(&b[44..48]) || b[48]!=4 || !zero(&b[49..64]) ||
       b[64]!=13 || b[65+5*n]!=26 {return false;}
    for i in 0..n {
        let rec=&b[65+5*i..70+5*i];
        if rec[0]!=b' ' {return false;}
        let val=&rec[1..];
        let first=match val.iter().position(|v|*v!=b' '){Some(v)=>v,None=>return false};
        if !val[first..].iter().all(u8::is_ascii_digit)||
           (val.len()-first>1&&val[first]==b'0'){return false;}
    }
    true
}
pub fn parse(shp:&[u8],shx:&[u8],dbf:&[u8])->Option<Vec<[f64;2]>>{
    if shp.len()<100 || (shp.len()-100)%28!=0 {return None;}
    let n=(shp.len()-100)/28;
    if n>MAX || shx.len()!=100+8*n || !dbf_ok(dbf,n){return None;}
    let expected=header(shp)?;
    if expected!=header(shx)? || expected.iter().any(|v|!v.is_finite()||v.abs()>1e6){return None;}
    let mut points=Vec::with_capacity(n);
    for i in 0..n{
        let p=100+i*28;
        let x=100+i*8;
        if be32(shp,p)? != (i+1) as u32 || be32(shp,p+4)?!=10 || le32(shp,p+8)?!=1 ||
           be32(shx,x)?!=(p/2) as u32 || be32(shx,x+4)?!=10{return None;}
        let v=[f64le(shp,p+12)?,f64le(shp,p+20)?];
        if v.iter().any(|z|!z.is_finite()||z.abs()>1e6){return None;}
        points.push(v);
    }
    let mut bbox=[0.0;4];
    if let Some(first)=points.first(){
        bbox=[first[0],first[1],first[0],first[1]];
        for &[x,y] in &points{bbox[0]=bbox[0].min(x);bbox[1]=bbox[1].min(y);bbox[2]=bbox[2].max(x);bbox[3]=bbox[3].max(y);}
    }
    if expected!=bbox{return None;}
    Some(points)
}
pub fn read(shp:&[u8],shx:&[u8],dbf:&[u8],pos:Pos)->Vec<[f64;2]>{
    parse(shp,shx,dbf).unwrap_or_else(||fail(pos,BAD))
}
pub fn point(list:&[[f64;2]],index:i128,axis:usize,pos:Pos)->f64{
    let n=list.len() as i128;
    let i=if index<0{index+n}else{index};
    if i<0||i>=n||axis>1{fail(pos,"IndexError: shapefile POINT projection out of range");}
    list[i as usize][axis]
}
pub fn shape_type(list:&[[f64;2]],index:i128,pos:Pos)->i128{
    point(list,index,0,pos);
    1
}
