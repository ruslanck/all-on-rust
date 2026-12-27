// Parser for the one exact admitted LALR arithmetic grammar. No evaluation,
// general grammar loading, callbacks, dynamic productions, or external data.
use super::py_rt::{fail,Pos};
type Result<T> = std::result::Result<T,&'static str>;
const ERR:&str="ValueError: lark outside bounded fixed arithmetic grammar";
#[derive(Clone,Copy)]
enum Tok<'a>{Number(&'a str),Plus,Minus,Times,Div,Open,Close}
enum Tree<'a>{Number(&'a str),Binary(&'static str,Box<Tree<'a>>,Box<Tree<'a>>)}
fn lex(s:&str)->Result<Vec<Tok<'_>>>{
    if s.len()>1024||!s.is_ascii(){return Err(ERR);}
    let b=s.as_bytes();let mut i=0;let mut count=0;let mut t=Vec::new();
    while i<b.len(){
        let c=b[i];i+=1;
        if c==b' '||c==b'\t'{continue;}
        let token=match c{
            b'0'..=b'9'=>{
                let begin=i-1;
                while i<b.len()&&b[i].is_ascii_digit(){i+=1;}
                count+=1;
                if count>64||i-begin>16{return Err(ERR);}
                Tok::Number(&s[begin..i])
            },
            b'+'=>Tok::Plus,b'-'=>Tok::Minus,b'*'=>Tok::Times,b'/'=>Tok::Div,
            b'('=>Tok::Open,b')'=>Tok::Close,_=>return Err(ERR)
        };
        t.push(token);if t.len()>256{return Err(ERR);}
    }
    Ok(t)
}
struct Parser<'a>{t:Vec<Tok<'a>>,i:usize}
impl<'a> Parser<'a>{
    fn sum(&mut self,depth:usize)->Result<Tree<'a>>{
        let mut x=self.product(depth)?;
        loop{
            let op=match self.t.get(self.i){Some(Tok::Plus)=>"add",Some(Tok::Minus)=>"sub",_=>break};
            self.i+=1;let y=self.product(depth)?;
            x=Tree::Binary(op,Box::new(x),Box::new(y));
        }Ok(x)
    }
    fn product(&mut self,depth:usize)->Result<Tree<'a>>{
        let mut x=self.atom(depth)?;
        loop{
            let op=match self.t.get(self.i){Some(Tok::Times)=>"mul",Some(Tok::Div)=>"div",_=>break};
            self.i+=1;let y=self.atom(depth)?;
            x=Tree::Binary(op,Box::new(x),Box::new(y));
        }Ok(x)
    }
    fn atom(&mut self,depth:usize)->Result<Tree<'a>>{
        match self.t.get(self.i).copied(){
            Some(Tok::Number(n))=>{self.i+=1;Ok(Tree::Number(n))},
            Some(Tok::Open) if depth<16=>{
                self.i+=1;let x=self.sum(depth+1)?;
                if !matches!(self.t.get(self.i),Some(Tok::Close)){return Err(ERR);}
                self.i+=1;Ok(x)
            },
            _=>Err(ERR)
        }
    }
}
fn render(t:&Tree<'_>,depth:usize,out:&mut String){
    for _ in 0..depth{out.push_str("  ");}
    match t {
        Tree::Number(n)=>{out.push_str("number\t");out.push_str(n);out.push('\n');},
        Tree::Binary(op,a,b)=>{
            out.push_str(op);out.push('\n');render(a,depth+1,out);render(b,depth+1,out);
        }
    }
}
pub(super) fn parse_pretty(s:&str)->Result<String>{
    let mut parser=Parser{t:lex(s)?,i:0};
    let tree=parser.sum(0)?;
    if parser.i!=parser.t.len(){return Err(ERR);}
    let mut out=String::from("start\n");
    render(&tree,1,&mut out);
    if out.len()>32768{return Err(ERR);}
    Ok(out)
}
pub fn pretty(s:&str,pos:Pos)->String{
    parse_pretty(s).unwrap_or_else(|e|fail(pos,e))
}
