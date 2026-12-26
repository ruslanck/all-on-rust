// One in-memory PDF for a fixed Letter/pt/Helvetica12 FPDF cell workflow.
// Canonical independent PDF serialization; semantic equivalence, not byte identity.
use super::py_rt::{fail,Pos};
const HEADER:&[u8]=b"%PDF-1.4\n";
const OBJECTS:[&[u8];4]=[
 b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
 b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
 b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
 b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
];
pub fn render(text:&str,pos:Pos)->String{
 let mut encoded=Vec::with_capacity(1024);
 let mut count=0usize;
 for ch in text.chars(){
   count+=1;
   let c=ch as u32;
   if count>256 || !(matches!(c,32..=126|160..=255)){fail(pos,"ValueError: FPDF text outside bounded Latin-1 cell grammar");}
   let b=c as u8;
   if matches!(b,b'('|b')'|b'\\'){
     encoded.push(b'\\');encoded.push(b);
   }else if b>=160{
     encoded.extend_from_slice(&[b'\\',b'0'+(b>>6),b'0'+((b>>3)&7),b'0'+(b&7)]);
   }else{encoded.push(b);}
 }
 if count==0{fail(pos,"ValueError: FPDF text outside bounded Latin-1 cell grammar");}
 let mut stream=b"BT\n/F1 12 Tf\n31.18 754.05 Td\n(".to_vec();
 stream.extend_from_slice(&encoded);stream.extend_from_slice(b") Tj\nET\n");
 let mut pdf=HEADER.to_vec();
 let mut offsets=[0usize;5];
 for (i,obj) in OBJECTS.into_iter().enumerate(){offsets[i]=pdf.len();pdf.extend_from_slice(obj);}
 offsets[4]=pdf.len();
 pdf.extend_from_slice(format!("5 0 obj\n<< /Length {} >>\nstream\n",stream.len()).as_bytes());
 pdf.extend_from_slice(&stream);pdf.extend_from_slice(b"endstream\nendobj\n");
 let xref=pdf.len();pdf.extend_from_slice(b"xref\n0 6\n0000000000 65535 f \n");
 for o in offsets{pdf.extend_from_slice(format!("{o:010} 00000 n \n").as_bytes());}
 pdf.extend_from_slice(format!("trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").as_bytes());
 debug_assert!(pdf.len()<=2048);
 String::from_utf8(super::py_base64::encode(&pdf)).expect("base64 ASCII")
}
