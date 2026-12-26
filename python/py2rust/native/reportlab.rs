// Canonical one-page PDF renderer of one ASCII Helvetica 12 drawString.
// No external font assets, general PDF engine, files, links or metadata.
// PDF bytes deliberately differ from ReportLab; page/font/text match.
use super::py_rt::{fail,Pos};
const HEADER:&[u8]=b"%PDF-1.4\n";
const OBJECTS:[&[u8];4]=[
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
    b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
];
const CONTENT_START:&[u8]=b"BT\n/F1 12 Tf\n72 720 Td\n(";
const CONTENT_END:&[u8]=b") Tj\nET\n";
struct Canvas { font_set:bool, text:Option<String> }
impl Canvas {
    fn new()->Self{Self{font_set:false,text:None}}
    fn set_helvetica12(&mut self){self.font_set=true;}
    fn draw_string(&mut self,text:&str,pos:Pos){
        let b=text.as_bytes();
        if !self.font_set||self.text.is_some()||!(1..=256).contains(&b.len())
            ||!b.iter().all(|&c|(32..=126).contains(&c)&&!matches!(c,b'('|b')'|b'\\')){
            fail(pos,"ValueError: ReportLab text outside one Helvetica12 ASCII run grammar");
        }
        self.text=Some(text.to_owned());
    }
    fn save(self,pos:Pos)->Vec<u8>{
        let text=self.text.unwrap_or_else(||fail(pos,"ValueError: ReportLab requires one text run before save"));
        let mut pdf=Vec::with_capacity(1024);
        pdf.extend_from_slice(HEADER);
        let mut offsets=[0usize;5];
        for (i,obj) in OBJECTS.into_iter().enumerate(){offsets[i]=pdf.len();pdf.extend_from_slice(obj)}
        offsets[4]=pdf.len();
        let length=CONTENT_START.len()+text.len()+CONTENT_END.len();
        pdf.extend_from_slice(format!("5 0 obj\n<< /Length {length} >>\nstream\n").as_bytes());
        pdf.extend_from_slice(CONTENT_START);pdf.extend_from_slice(text.as_bytes());pdf.extend_from_slice(CONTENT_END);
        pdf.extend_from_slice(b"endstream\nendobj\n");
        let xref=pdf.len();
        pdf.extend_from_slice(b"xref\n0 6\n0000000000 65535 f \n");
        for offset in offsets{pdf.extend_from_slice(format!("{offset:010} 00000 n \n").as_bytes());}
        pdf.extend_from_slice(format!("trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").as_bytes());
        debug_assert!(pdf.len()<=1024);
        pdf
    }
}
pub fn render(text:&str,pos:Pos)->String{
    let mut canvas=Canvas::new();
    canvas.set_helvetica12();
    canvas.draw_string(text,pos);
    let pdf=canvas.save(pos);
    String::from_utf8(super::py_base64::encode(&pdf)).expect("base64 ASCII")
}
