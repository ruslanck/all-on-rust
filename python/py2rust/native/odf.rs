// Bounded original ODF 1.2 text package: one plain paragraph, no external
// assets or file access. Byte/metadata/style identity is not promised.
use super::py_rt::{fail,Pos};
const MIME:&str="application/vnd.oasis.opendocument.text";
const STYLES:&str=r#"<office:document-styles xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" office:version="1.2"><office:styles/></office:document-styles>"#;
const META:&str=r#"<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" office:version="1.2"><office:meta/></office:document-meta>"#;
const MANIFEST:&str=r#"<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text" manifest:version="1.2"/><manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/><manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/><manifest:file-entry manifest:full-path="meta.xml" manifest:media-type="text/xml"/></manifest:manifest>"#;
pub fn workflow(text:&str,pos:Pos)->String{
 let mut count=0usize;let mut escaped=String::new();
 for c in text.chars(){count+=1;if count>256||(c as u32 &0xffff)>=0xfffe||!matches!(c,'\t'|'\n'|'\r'|'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}'){
  fail(pos,"ValueError: odf text outside bounded XML-compatible grammar");
 }
 match c{'&'=>escaped.push_str("&amp;"),'<'=>escaped.push_str("&lt;"),'>'=>escaped.push_str("&gt;"),_=>escaped.push(c)}
 }
 let paragraph=if text.is_empty(){"<text:p/>".to_owned()}else{format!("<text:p>{escaped}</text:p>")};
 let content=format!(r#"<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2"><office:body><office:text>{paragraph}</office:text></office:body></office:document-content>"#);
 let parts=[("mimetype",MIME),("content.xml",content.as_str()),("styles.xml",STYLES),("meta.xml",META),("META-INF/manifest.xml",MANIFEST)];
 String::from_utf8(super::py_base64::encode(&zip(&parts))).expect("base64 ASCII")
}
fn le16(out:&mut Vec<u8>,n:u16){out.extend_from_slice(&n.to_le_bytes());}
fn le32(out:&mut Vec<u8>,n:u32){out.extend_from_slice(&n.to_le_bytes());}
fn crc32(data:&[u8])->u32{
 let mut c=0xffff_ffffu32;
 for &b in data{c^=u32::from(b);for _ in 0..8{c=if c&1!=0{(c>>1)^0xedb8_8320}else{c>>1};}}
 !c
}
fn zip(parts:&[(&str,&str)])->Vec<u8>{
 let mut out=Vec::with_capacity(4096);
 let mut central=Vec::with_capacity(200);
 for &(name,text) in parts {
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
 le32(&mut out,0x06054b50);le16(&mut out,0);le16(&mut out,0);le16(&mut out,parts.len() as u16);le16(&mut out,parts.len() as u16);
 le32(&mut out,size);le32(&mut out,addr);le16(&mut out,0);debug_assert!(out.len()<=8192);
 out
}
