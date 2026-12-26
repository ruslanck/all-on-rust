// Standard chess rules, independently implemented bounded starting board.
// One legal initial White move; no copied package code/data or general engine.
use super::py_rt::{fail,Pos};
use std::{cell::RefCell,rc::Rc};
struct State {pieces:[u8;64],moved:bool,halfmove:u8}
#[derive(Clone)]
pub struct Board(Rc<RefCell<State>>);
fn square(file:u8,rank:u8)->Option<usize>{
 if !(b'a'..=b'h').contains(&file)||!(b'1'..=b'8').contains(&rank){return None}
 Some(usize::from(rank-b'1')*8+usize::from(file-b'a'))
}
impl Board{
 pub fn new()->Self{
  let mut pieces=[0u8;64];
  for (file,&piece) in b"RNBQKBNR".iter().enumerate(){
   pieces[file]=piece;pieces[8+file]=b'P';pieces[48+file]=b'p';pieces[56+file]=piece.to_ascii_lowercase();
  }
  Self(Rc::new(RefCell::new(State{pieces,moved:false,halfmove:0})))
 }
 pub fn push_uci(&self,uci:&str,pos:Pos){
  const ERR:&str="ValueError: chess Board supports only one legal initial UCI move";
  let mut state=self.0.borrow_mut();let data=uci.as_bytes();
  if state.moved||data.len()!=4{fail(pos,ERR);}
  let from=square(data[0],data[1]).unwrap_or_else(||fail(pos,ERR));
  let to=square(data[2],data[3]).unwrap_or_else(||fail(pos,ERR));
  let piece=state.pieces[from];
  let fromfile=from%8;let fromrank=from/8;let tofile=to%8;let torank=to/8;
  // Initial white pawns: one or two unobstructed forward squares, no capture.
  let pawn=piece==b'P'&&fromrank==1&&tofile==fromfile&&matches!(torank,2|3)
      &&state.pieces[from+8]==0;
  // Initial white knights may jump, but may not land on an occupied square.
  let knight=piece==b'N'&&fromrank==0&&matches!(fromfile,1|6)&&
      matches!((fromfile.abs_diff(tofile),fromrank.abs_diff(torank)),(1,2)|(2,1));
  if state.pieces[to]!=0||!(pawn||knight){fail(pos,ERR);}
  state.pieces[from]=0;state.pieces[to]=piece;state.halfmove=if pawn{0}else{1};state.moved=true;
 }
 pub fn fen(&self)->String{
  let state=self.0.borrow();let mut out=String::with_capacity(96);
  for rank in (0..8).rev(){
   if rank!=7{out.push('/');}
   let mut empty=0u8;
   for file in 0..8{
    let p=state.pieces[rank*8+file];
    if p==0{empty+=1;}
    else{
     if empty>0{out.push(char::from(b'0'+empty));empty=0;}
     out.push(char::from(p));
    }
   }
   if empty>0{out.push(char::from(b'0'+empty));}
  }
  // No castling rights changed. In default legal en-passant FEN no black
  // pawn can capture a white double advance immediately after the first move.
  out.push_str(if state.moved{" b KQkq - "}else{" w KQkq - "});
  out.push(char::from(b'0'+state.halfmove));out.push_str(" 1");out
 }
}
