// Bounded deterministic in-memory ZIP32/OOXML, one default Sheet1 and one
// explicit shared-string cell. Independent fixed ZIP parts, previous modules
// unchanged. Semantic sheet/cell projection only, not XlsxWriter bytes.
use super::py_rt::{fail,Pos};
const TYPES:&str=r#"<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>"#;
const ROOT_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>"#;
const BOOK:&str=r#"<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>"#;
const BOOK_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>"#;
const SHEET:&str=r#"<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="A1:A1"/><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row></sheetData></worksheet>"#;
fn le16(out:&mut Vec<u8>,n:u16){out.extend_from_slice(&n.to_le_bytes());}
fn le32(out:&mut Vec<u8>,n:u32){out.extend_from_slice(&n.to_le_bytes());}
fn crc32(data:&[u8])->u32{
 let mut c=0xffff_ffffu32;
 for &b in data{c^=u32::from(b);for _ in 0..8{c=if c&1!=0{(c>>1)^0xedb8_8320}else{c>>1};}}
 !c
}
fn zip(shared:&str)->Vec<u8>{
 let parts=[("[Content_Types].xml",TYPES),("_rels/.rels",ROOT_RELS),("xl/workbook.xml",BOOK),("xl/_rels/workbook.xml.rels",BOOK_RELS),("xl/worksheets/sheet1.xml",SHEET),("xl/sharedStrings.xml",shared)];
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
 le32(&mut out,0x06054b50);le16(&mut out,0);le16(&mut out,0);le16(&mut out,6);le16(&mut out,6);
 le32(&mut out,size);le32(&mut out,addr);le16(&mut out,0);debug_assert!(out.len()<=8192);
 out
}

fn looks_encoded(s:&str)->bool {
 s.as_bytes().windows(7).any(|p|p[0]==b'_'&&matches!(p[1],b'x'|b'X')&&p[2..6].iter().all(u8::is_ascii_hexdigit)&&p[6]==b'_')
 || s.as_bytes().windows(6).any(|p|p.eq_ignore_ascii_case(b"x005f_"))
}
pub fn render_text(value:&str,pos:Pos)->String {
 if looks_encoded(value){fail(pos,"ValueError: xlsxwriter XML escape-like text excluded");}
 let mut escaped=String::new();let mut count=0usize;
 for c in value.chars(){
  count+=1;
  if count>256 || !matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{ff}'|'\u{400}'..='\u{4ff}') {
   fail(pos,"ValueError: xlsxwriter text outside bounded printable cell grammar");
  }
  match c{'&'=>escaped.push_str("&amp;"),'<'=>escaped.push_str("&lt;"),'>'=>escaped.push_str("&gt;"),_=>escaped.push(c)}
 }
 if count==0{fail(pos,"ValueError: xlsxwriter text outside bounded printable cell grammar");}
 let shared=format!(r#"<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="1" uniqueCount="1"><si><t xml:space="preserve">{escaped}</t></si></sst>"#);
 String::from_utf8(super::py_base64::encode(&zip(&shared))).expect("base64 ASCII")
}
