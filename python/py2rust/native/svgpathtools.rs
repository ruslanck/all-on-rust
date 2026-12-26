// Restricted single absolute M/L SVG path: no DOM, curves, rendering or I/O.
// Coordinates are bounded exact integers; one segment uses f64 hypot just
// like the pinned CPython abs(complex delta) on the tested Linux target.
use super::py_rt::{fail, Pos};
fn coord(token: &str) -> Result<i32, &'static str> {
    let (negative,digits)=if let Some(r)=token.strip_prefix('-'){(true,r)}
        else if let Some(r)=token.strip_prefix('+'){(false,r)}else{(false,token)};
    if !(1..=4).contains(&digits.len()) || (digits.len()>1&&digits.starts_with('0'))
        || !digits.bytes().all(|b|b.is_ascii_digit()) {
        return Err("coordinate requires canonical decimal integer");
    }
    let mag=digits.parse::<i32>().map_err(|_|"invalid coordinate")?;
    if mag>1024 {return Err("coordinate exceeds absolute bound 1024");}
    Ok(if negative {-mag}else{mag})
}
pub fn parse(source:&str)->Result<f64,&'static str>{
    if source.is_empty() || source.len()>128 || !source.is_ascii() {
        return Err("source requires 1..128 ASCII bytes");
    }
    let mut tokens=source.split(|c|matches!(c,' '|'\t'|'\r'|'\n')).filter(|s|!s.is_empty());
    if tokens.next()!=Some("M") {return Err("expected explicit absolute M command");}
    let x=coord(tokens.next().ok_or("missing M x coordinate")?)?;
    let y=coord(tokens.next().ok_or("missing M y coordinate")?)?;
    if tokens.next()!=Some("L"){return Err("expected explicit absolute L command");}
    let xx=coord(tokens.next().ok_or("missing L x coordinate")?)?;
    let yy=coord(tokens.next().ok_or("missing L y coordinate")?)?;
    if tokens.next().is_some(){return Err("only one explicit straight segment is supported");}
    Ok(f64::from(xx-x).hypot(f64::from(yy-y)))
}
pub fn length(source:&str,pos:Pos)->f64{
    parse(source).unwrap_or_else(|message|fail(pos,&format!("svgpathtools subset path error: {message}")))
}
