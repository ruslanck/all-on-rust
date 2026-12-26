// Canonical in-memory ZIP32/OOXML, exactly one worksheet and one literal cell.
// Stored entries only; no external resources, general input parser or files.
use super::py_rt::{fail,Pos};
const TYPES:&str=r#"<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>"#;
const ROOT_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>"#;
const BOOK:&str=r#"<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet" sheetId="1" r:id="rId1"/></sheets></workbook>"#;
const BOOK_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>"#;
const SHEET_START:&str=r#"<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="A1:A1"/><sheetData><row r="1">"#;
const SHEET_END:&str="</row></sheetData></worksheet>";
const ERRORS:[&str;7]=["#NULL!","#DIV/0!","#VALUE!","#REF!","#NAME?","#NUM!","#N/A"];
fn le16(out:&mut Vec<u8>,n:u16){out.extend_from_slice(&n.to_le_bytes());}
fn le32(out:&mut Vec<u8>,n:u32){out.extend_from_slice(&n.to_le_bytes());}
fn crc32(data:&[u8])->u32{
 let mut c=0xffff_ffffu32;
 for &b in data{c^=u32::from(b);for _ in 0..8{c=if c&1!=0{(c>>1)^0xedb8_8320}else{c>>1};}}
 !c
}
fn zip(sheet:&str)->Vec<u8>{
 let parts=[("[Content_Types].xml",TYPES),("_rels/.rels",ROOT_RELS),("xl/workbook.xml",BOOK),("xl/_rels/workbook.xml.rels",BOOK_RELS),("xl/worksheets/sheet1.xml",sheet)];
 let mut out=Vec::with_capacity(4096);
 let mut central=Vec::with_capacity(400);
 for (name,text) in parts {
  let n=name.as_bytes();let data=text.as_bytes();let size=data.len() as u32;let crc=crc32(data);let offset=out.len() as u32;
  // Local header: stored, no extras/descriptors, deterministic 1980-01-01 timestamp.
  le32(&mut out,0x04034b50);le16(&mut out,20);le16(&mut out,0);le16(&mut out,0);
  le16(&mut out,0);le16(&mut out,33);le32(&mut out,crc);le32(&mut out,size);le32(&mut out,size);
  le16(&mut out,n.len() as u16);le16(&mut out,0);out.extend_from_slice(n);out.extend_from_slice(data);
  // Corresponding central-directory entry.
  le32(&mut central,0x02014b50);le16(&mut central,20);le16(&mut central,20);
  le16(&mut central,0);le16(&mut central,0);le16(&mut central,0);le16(&mut central,33);
  le32(&mut central,crc);le32(&mut central,size);le32(&mut central,size);
  le16(&mut central,n.len() as u16);le16(&mut central,0);le16(&mut central,0);
  le16(&mut central,0);le16(&mut central,0);le32(&mut central,0);le32(&mut central,offset);
  central.extend_from_slice(n);
 }
 let addr=out.len() as u32;let size=central.len() as u32;out.extend_from_slice(&central);
 le32(&mut out,0x06054b50);le16(&mut out,0);le16(&mut out,0);le16(&mut out,5);le16(&mut out,5);
 le32(&mut out,size);le32(&mut out,addr);le16(&mut out,0);debug_assert!(out.len()<=4096);
 out
}
fn render(cell:&str)->String{
 let sheet=format!("{SHEET_START}{cell}{SHEET_END}");
 String::from_utf8(super::py_base64::encode(&zip(&sheet))).expect("base64 ASCII")
}
pub fn render_text(value:&str,pos:Pos)->String{
 if value.starts_with('=')||ERRORS.contains(&value){fail(pos,"ValueError: openpyxl nonformula literal text required");}
 let mut escaped=String::new();let mut count=0usize;
 for c in value.chars(){
  count+=1;
  if count>256 || !matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{ff}'|'\u{400}'..='\u{4ff}'){
   fail(pos,"ValueError: openpyxl text outside bounded printable cell grammar");
  }
  match c{'&'=>escaped.push_str("&amp;"),'<'=>escaped.push_str("&lt;"),'>'=>escaped.push_str("&gt;"),_=>escaped.push(c)}
 }
 if count==0{fail(pos,"ValueError: openpyxl text outside bounded printable cell grammar");}
 render(&format!(r#"<c r="A1" t="inlineStr"><is><t xml:space="preserve">{escaped}</t></is></c>"#))
}
pub fn render_int(value:i128,pos:Pos)->String{
 if !(-999_999_999_999_999..=999_999_999_999_999).contains(&value){
  fail(pos,"ValueError: openpyxl integer outside fifteen-digit cell grammar");
 }
 render(&format!(r#"<c r="A1" t="n"><v>{value}</v></c>"#))
}
