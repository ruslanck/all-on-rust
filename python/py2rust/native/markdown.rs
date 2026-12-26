// Deliberately limited plain text and ATX headings, not a general Markdown
// processor. Only fixed HTML tags and escaped text are emitted.
use super::py_rt::{fail,Pos};
type Err = &'static str;

fn valid_plain(s:&str)->Result<(),Err> {
    if s.is_empty() || s.chars().any(|c| matches!(c,'#'|'*'|'_'|'\x60'|'['|']'|'\\'|'~')) {
        return Err("unsupported Markdown inline markup or empty heading");
    }
    let lower=s.to_ascii_lowercase();
    if ["://","www.","mailto:","file:","http:","https:","ftp:"].iter().any(|v|lower.contains(v)){
        return Err("URL-like text outside restricted Markdown grammar");
    }
    let b=s.as_bytes();
    for (i,c) in b.iter().enumerate(){
        if *c==b'<' && b.get(i+1)!=Some(&b' ') {
            return Err("raw HTML or markup outside restricted grammar");
        }
        if *c==b'&' && b.get(i+1).is_some_and(|n|*n!=b' ') {
            return Err("entity-like text outside restricted grammar");
        }
    }
    Ok(())
}
fn escape(s:&str)->String{
    let mut out=String::new();
    for c in s.chars(){
        match c {'&'=>out.push_str("&amp;"),'<'=>out.push_str("&lt;"),'>'=>out.push_str("&gt;"),_=>out.push(c)}
    }
    out
}
fn heading(line:&str)->Result<(usize,&str),Err> {
    let n=line.bytes().take_while(|b|*b==b'#').count();
    if n==0 || n>6 || line.as_bytes().get(n)!=Some(&b' ') {
        return Err("expected ATX heading level 1..6 followed by ASCII space");
    }
    let mut body=line[n..].trim_start_matches(' ');
    let trailing=body.bytes().rev().take_while(|b|*b==b'#').count();
    if trailing>0 {
        if trailing>6 || trailing==body.len() || body.as_bytes().get(body.len()-trailing-1)!=Some(&b' ') {
            return Err("closing ATX heading marker must be 1..6 hashes after ASCII space");
        }
        body=&body[..body.len()-trailing];
    }
    body=body.trim_end_matches(' ');
    valid_plain(body)?;
    Ok((n,body))
}
fn paragraph_line(line:&str)->Result<(),Err> {
    if line.starts_with([' ','-','+','>','=']) || line.ends_with("  ") {
        return Err("indentation, block markup or hard line break outside restricted Markdown grammar");
    }
    let digits=line.bytes().take_while(|b|b.is_ascii_digit()).count();
    if digits>0 && line[digits..].starts_with(". ") {
        return Err("ordered lists outside restricted Markdown grammar");
    }
    valid_plain(line)
}
fn flush(para:&mut String,blocks:&mut Vec<String>){
    if !para.is_empty(){
        blocks.push(format!("<p>{}</p>",escape(para)));
        para.clear();
    }
}
fn render(s:&str)->Result<String,Err>{
    if s.len()>4096 {return Err("Markdown exceeds 4096 UTF-8 bytes");}
    if s.chars().any(|c| (c.is_ascii_control() && !matches!(c,'\r'|'\n')) || (c.is_whitespace() && !matches!(c,' '| '\r'|'\n'))) {
        return Err("disallowed control or whitespace in restricted Markdown");
    }
    let normalized=s.replace("\r\n","\n").replace('\r',"\n");
    if normalized.split('\n').count()>64 {return Err("Markdown exceeds 64 lines");}
    let mut para=String::new();
    let mut blocks=Vec::new();
    for line in normalized.split('\n') {
        if line.bytes().all(|b|b==b' ') {
            if line.len()>3 {return Err("blank line exceeds 3 spaces");}
            flush(&mut para,&mut blocks);
        } else if line.starts_with('#') {
            let (n,body)=heading(line)?;
            flush(&mut para,&mut blocks);
            blocks.push(format!("<h{n}>{}</h{n}>",escape(body)));
        } else {
            paragraph_line(line)?;
            if !para.is_empty(){para.push('\n');}
            para.push_str(line);
        }
    }
    flush(&mut para,&mut blocks);
    Ok(blocks.join("\n"))
}
pub fn markdown(s:&str,pos:Pos)->String{
    render(s).unwrap_or_else(|e|fail(pos,&format!("markdown restricted grammar error: {e}")))
}
