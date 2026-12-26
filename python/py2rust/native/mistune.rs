// A deliberately restricted ordinary-paragraph renderer, not a general
// Markdown parser. No raw HTML, links, extensions, code or I/O.
use super::py_rt::{fail,Pos};

fn visible(c:char)->bool {
    matches!(c,'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}')&&!c.is_whitespace()
}
fn escaped(text:&str,out:&mut String) {
    for c in text.chars() {
        match c {
            '&'=>out.push_str("&amp;"), '<'=>out.push_str("&lt;"), '>'=>out.push_str("&gt;"),
            '"'=>out.push_str("&quot;"), _=>out.push(c),
        }
    }
}
fn render(source:&str)->Result<String,&'static str>{
    if source.len()>4096 || source.chars().any(|c|!(matches!(c,'\r'|'\n'|' '..='~')||visible(c))) {
        return Err("literal exceeds Markdown byte/character limits");
    }
    let normalized=source.replace("\r\n","\n").replace('\r',"\n");
    if normalized.split('\n').count()>64{return Err("Markdown exceeds 64 lines");}
    let mut out=String::new();
    let mut paragraph=false;
    for line in normalized.split('\n') {
        if line.bytes().all(|b|b==b' ') {
            if line.len()>3{return Err("blank line exceeds 3 spaces");}
            if paragraph {out.push_str("</p>\n"); paragraph=false;}
            continue;
        }
        let first=line.chars().next().unwrap();
        if !(first.is_ascii_alphanumeric()||visible(first)) || line.ends_with("  "){
            return Err("Markdown indentation/block markup or hard break outside subset");
        }
        let digits=line.bytes().take_while(|b|b.is_ascii_digit()).count();
        if digits>0 {
            let tail=&line[digits..];
            if (tail.starts_with('.')||tail.starts_with(')')) &&
                (tail.len()==1||tail.as_bytes().get(1)==Some(&b' ')) {
                return Err("ordered list marker outside paragraph subset");
            }
        }
        if line.chars().any(|c|matches!(c,'#'|'*'|'_'|'\x60'|'['|']'|'\\'|'~'|'/'|'@')){
            return Err("inline markup or URL-like text outside paragraph subset");
        }
        let lower=line.to_ascii_lowercase();
        if ["www.","mailto:","file:","http:","https:","ftp:"].iter().any(|x|lower.contains(x)){
            return Err("URL-like text outside paragraph subset");
        }
        let bytes=line.as_bytes();
        for (i,&b) in bytes.iter().enumerate(){
            if matches!(b,b'<'|b'&') && bytes.get(i+1).is_some_and(|x|*x!=b' '){
                return Err("raw markup or entity-like text outside paragraph subset");
            }
        }
        if paragraph {out.push('\n');} else {out.push_str("<p>"); paragraph=true;}
        escaped(line.trim_end_matches(' '),&mut out);
    }
    if paragraph {out.push_str("</p>\n");}
    Ok(out)
}

pub fn markdown(source:&str,pos:Pos)->String{
    render(source).unwrap_or_else(|e|fail(pos,&format!("mistune restricted grammar error: {e}")))
}
