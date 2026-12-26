// Standalone QR Code Model 2, version 1-L, byte mode, mask pattern 0.
// Construct codewords, Reed-Solomon parity, and module layout algorithmically.
type Matrix=[[bool;21];21];
type Result<T>=std::result::Result<T,&'static str>;

fn gf_mul(mut a:u8,mut b:u8)->u8 {
    let mut v=0;
    for _ in 0..8 {
        if b&1!=0 {v^=a;}
        let carry=a&0x80!=0;a<<=1;
        if carry {a^=0x1d;} // x^8+x^4+x^3+x^2+1
        b>>=1;
    }
    v
}
fn codewords(data:&[u8],extra_zero_pad:bool)->Result<[u8;26]> {
    if data.is_empty() || data.len()>17 || !data.is_ascii() {
        return Err("QR requires 1..17 ASCII bytes in byte mode");
    }
    let mut bits=Vec::with_capacity(152);
    fn append(bits:&mut Vec<bool>,value:usize,n:usize) {
        for i in (0..n).rev() {bits.push((value>>i)&1!=0);}
    }
    append(&mut bits,4,4); // byte mode indicator
    append(&mut bits,data.len(),8);
    for &b in data {append(&mut bits,b as usize,8);}
    let terminator=(152-bits.len()).min(4);
    append(&mut bits,0,terminator);
    while bits.len()%8!=0 {bits.push(false);}
    let mut words=[0u8;26];
    let mut used=0;
    for octet in bits.chunks_exact(8){
        words[used]=octet.iter().fold(0u8,|v,&bit|(v<<1)|u8::from(bit));used+=1;
    }
    // A reference-specific alternate padding policy is used by Segno.
    // qrcode uses the ordinary alternating pad words immediately.
    if extra_zero_pad && used<19 {used+=1;}
    let mut pad=0xec;
    while used<19 {words[used]=pad;used+=1;pad^=0xfd;} // alternate EC,11
    // Generator polynomial g(x)=product(x+alpha^i), i=0..6.
    let mut generator=vec![1u8];
    let mut root=1u8;
    for _ in 0..7 {
        let mut next=vec![0u8;generator.len()+1];
        for (i,&c) in generator.iter().enumerate(){
            next[i]^=c;next[i+1]^=gf_mul(c,root);
        }
        generator=next;root=gf_mul(root,2);
    }
    let mut remainder=words;
    for i in 0..19 {
        let factor=remainder[i];
        for (j,&g) in generator.iter().enumerate(){
            remainder[i+j]^=gf_mul(g,factor);
        }
    }
    words[19..].copy_from_slice(&remainder[19..]);
    Ok(words)
}
struct Grid {modules:Matrix,reserved:Matrix}
impl Grid {
    fn new()->Self{Self{modules:[[false;21];21],reserved:[[false;21];21]}}
    fn function(&mut self,x:usize,y:usize,black:bool){
        self.modules[y][x]=black;self.reserved[y][x]=true;
    }
    fn finder(&mut self,cx:i32,cy:i32) {
        for dy in -4i32..=4 {for dx in -4i32..=4 {
            let x=cx+dx;let y=cy+dy;
            if (0..21).contains(&x)&&(0..21).contains(&y){
                let dist=dx.abs().max(dy.abs());
                self.function(x as usize,y as usize,dist!=2&&dist!=4);
            }
        }}
    }
    fn format(&mut self){
        // ECL L=01, mask pattern=000. Compute BCH(15,5) remainder and XOR mask.
        let payload=0b01000u32;
        let mut rem=payload<<10;
        for i in (10..=14).rev(){if (rem>>i)&1!=0{rem^=0x537<<(i-10);}}
        let bits=((payload<<10)|rem)^0x5412;
        let bit=|i:usize|(bits>>i)&1!=0;
        for i in 0..6 {self.function(8,i,bit(i));}
        self.function(8,7,bit(6));self.function(8,8,bit(7));self.function(7,8,bit(8));
        for i in 9..15 {self.function(14-i,8,bit(i));}
        for i in 0..8 {self.function(20-i,8,bit(i));}
        for i in 8..15 {self.function(8,6+i,bit(i));}
        self.function(8,13,true); // permanent dark module
    }
    fn place(&mut self,words:&[u8;26])->Result<()> {
        let mut right=20i32;let mut upward=true;let mut at=0usize;
        while right>=1 {
            if right==6{right=5;}
            for v in 0..21 {
                let y=if upward{20-v}else{v};
                for x in [right as usize,right as usize-1]{
                    if !self.reserved[y][x]{
                        if at>=208{return Err("QR frame placement exceeds codeword capacity");}
                        let bit=(words[at/8]>>(7-at%8))&1!=0;
                        self.modules[y][x]=bit^((x+y)%2==0);
                        at+=1;
                    }
                }
            }
            right-=2;upward=!upward;
        }
        if at!=208{return Err("QR frame placement incomplete");}
        Ok(())
    }
}
pub(super) fn encode(data:&[u8])->Result<Matrix>{encode_with_padding(data,false)}

pub(super) fn encode_with_padding(data:&[u8],extra_zero_pad:bool)->Result<Matrix>{
    let words=codewords(data,extra_zero_pad)?;
    let mut grid=Grid::new();
    grid.finder(3,3);grid.finder(17,3);grid.finder(3,17);
    for i in 8..13{
        grid.function(i,6,i%2==0);grid.function(6,i,i%2==0);
    }
    grid.format();
    grid.place(&words)?;
    Ok(grid.modules)
}
