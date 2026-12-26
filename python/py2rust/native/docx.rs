// Canonical in-memory OPC/WordprocessingML with exactly one paragraph.
// Ordinary literal Unicode text; no arbitrary document parsing, files or resources.
use super::py_rt::{fail,Pos};
const TYPES:&str=r#"<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>"#;
const ROOT_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>"#;
const DOC_START:&str=r#"<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>"#;
const DOC_END:&str=r#"<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1800" w:bottom="1440" w:left="1800" w:header="720" w:footer="720" w:gutter="0"/><w:cols w:space="720"/><w:docGrid w:linePitch="360"/></w:sectPr></w:body></w:document>"#;
fn le16(out:&mut Vec<u8>,n:u16){out.extend_from_slice(&n.to_le_bytes());}
fn le32(out:&mut Vec<u8>,n:u32){out.extend_from_slice(&n.to_le_bytes());}
fn crc32(data:&[u8])->u32{
 let mut c=0xffff_ffffu32;
 for &b in data{c^=u32::from(b);for _ in 0..8{c=if c&1!=0{(c>>1)^0xedb8_8320}else{c>>1};}}
 !c
}
fn zip(document:&str)->Vec<u8>{
 let parts=[("[Content_Types].xml",TYPES),("_rels/.rels",ROOT_RELS),("word/document.xml",document)];
 let mut out=Vec::with_capacity(4096);
 let mut central=Vec::with_capacity(200);
 for (name,text) in parts {
  let n=name.as_bytes();let data=text.as_bytes();let size=data.len() as u32;let crc=crc32(data);let offset=out.len() as u32;
  // ZIP32 stored data; deterministic 1980-01-01. No extras/descriptors.
  le32(&mut out,0x04034b50);le16(&mut out,20);le16(&mut out,0);le16(&mut out,0);
  le16(&mut out,0);le16(&mut out,33);le32(&mut out,crc);le32(&mut out,size);le32(&mut out,size);
  le16(&mut out,n.len() as u16);le16(&mut out,0);out.extend_from_slice(n);out.extend_from_slice(data);
  le32(&mut central,0x02014b50);le16(&mut central,20);le16(&mut central,20);
  le16(&mut central,0);le16(&mut central,0);le16(&mut central,0);le16(&mut central,33);
  le32(&mut central,crc);le32(&mut central,size);le32(&mut central,size);
  le16(&mut central,n.len() as u16);le16(&mut central,0);le16(&mut central,0);
  le16(&mut central,0);le16(&mut central,0);le32(&mut central,0);le32(&mut central,offset);
  central.extend_from_slice(n);
 }
 let addr=out.len() as u32;let size=central.len() as u32;out.extend_from_slice(&central);
 le32(&mut out,0x06054b50);le16(&mut out,0);le16(&mut out,0);le16(&mut out,3);le16(&mut out,3);
 le32(&mut out,size);le32(&mut out,addr);le16(&mut out,0);debug_assert!(out.len()<=4096);
 out
}
// Empty Paragraph contains zero runs. Nonempty contains one literal text run.
struct Paragraph {run:Option<String>}
impl Paragraph {
 fn new(text:&str,pos:Pos)->Self{
  let mut count=0usize;
  for c in text.chars(){
   count+=1;
   if count>256 || !matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}'){
    fail(pos,"ValueError: docx text outside bounded XML-compatible paragraph grammar");
   }
  }
  Self{run:if count==0{None}else{Some(text.to_owned())}}
 }
 fn text(&self)->String{self.run.as_deref().unwrap_or("").to_owned()}
 fn xml(&self)->String{
  if let Some(run)=&self.run{
   let mut escaped=String::new();
   for c in run.chars(){match c{'&'=>escaped.push_str("&amp;"),'<'=>escaped.push_str("&lt;"),'>'=>escaped.push_str("&gt;"),_=>escaped.push(c)}}
   format!(r#"<w:p><w:r><w:t xml:space="preserve">{escaped}</w:t></w:r></w:p>"#)
  }else{"<w:p/>".to_owned()}
 }
 fn save(&self)->String{
  let document=format!("{DOC_START}{}{DOC_END}",self.xml());
  String::from_utf8(super::py_base64::encode(&zip(&document))).expect("base64 ASCII")
 }
}
pub fn render(text:&str,pos:Pos)->String{Paragraph::new(text,pos).save()}
pub fn workflow(text:&str,pos:Pos)->(String,String){
 let p=Paragraph::new(text,pos);(p.text(),p.save())
}
