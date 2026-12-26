// Independent, minimal OPC / PresentationML with one blank layout/master,
// one slide and one text box. Semantic geometry/text only, not template/style
// or byte identity. No reference package/artifact, arbitrary input or I/O.
use super::py_rt::{fail,Pos};
const TYPES:&str=r#"<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/></Types>"#;
const ROOT_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>"#;
const BOOK:&str=r#"<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst><p:sldSz cx="9144000" cy="6858000" type="screen4x3"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>"#;
const BOOK_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/></Relationships>"#;
const SLIDE_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>"#;
const MASTER_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>"#;
const LAYOUT_RELS:&str=r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>"#;
const NS:&str=r#"xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships""#;
const GROUP:&str=r#"<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>"#;
const CLR_MAP:&str=r#"<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>"#;
const CLR_OVERRIDE:&str="<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>";
fn master()->String{
 format!(r#"<p:sldMaster {NS}><p:cSld name="Blank master"><p:spTree>{GROUP}</p:spTree></p:cSld>{CLR_MAP}<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>"#)
}
fn layout()->String{
 format!(r#"<p:sldLayout {NS} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{GROUP}</p:spTree></p:cSld>{CLR_OVERRIDE}</p:sldLayout>"#)
}
fn theme()->String{
 // A small original color/font/style scheme. The same simple neutral style
 // entries satisfy the format-matrix cardinalities; no external resources.
 let mut palette=String::new();
 for (name,hex) in [("dk1","000000"),("lt1","FFFFFF"),("dk2","263238"),("lt2","ECEFF1"),("accent1","1565C0"),("accent2","2E7D32"),("accent3","AD1457"),("accent4","EF6C00"),("accent5","6A1B9A"),("accent6","00838F"),("hlink","0000FF"),("folHlink","800080")]{
  palette.push_str(&format!(r#"<a:{name}><a:srgbClr val="{hex}"/></a:{name}>"#));
 }
 let font=r#"<a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/>"#;
 let fill=r#"<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>"#;
 let mut lines=String::new();
 for width in [6350,12700,19050]{lines.push_str(&format!(r#"<a:ln w="{width}">{fill}<a:prstDash val="solid"/></a:ln>"#));}
 let effects="<a:effectStyle><a:effectLst/></a:effectStyle>".repeat(3);
 let fills=fill.repeat(3);
 format!(r#"<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Minimal neutral"><a:themeElements><a:clrScheme name="Neutral">{palette}</a:clrScheme><a:fontScheme name="Arial"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme><a:fmtScheme name="Simple"><a:fillStyleLst>{fills}</a:fillStyleLst><a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst><a:bgFillStyleLst>{fills}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"#)
}
struct Textbox{x:i128,y:i128,w:i128,h:i128,text:String}
impl Textbox{
 fn new(x:i128,y:i128,w:i128,h:i128,text:&str,pos:Pos)->Self{
  if !(0..=9144000).contains(&x)||!(0..=6858000).contains(&y)||!(1..=9144000).contains(&w)||!(1..=6858000).contains(&h)||x+w>9144000||y+h>6858000{
   fail(pos,"ValueError: pptx textbox outside bounded slide EMU geometry");
  }
  if text.as_bytes().windows(7).any(|p|p[0]==b'_'&&matches!(p[1],b'x'|b'X')&&p[2..6].iter().all(u8::is_ascii_hexdigit)&&p[6]==b'_'){
   fail(pos,"ValueError: pptx XML escape-like text excluded");
  }
  let mut count=0usize;
  for c in text.chars(){count+=1;if count>256||!matches!(c,'\u{20}'..='\u{7e}'|'\u{a0}'..='\u{d7ff}'|'\u{e000}'..='\u{fffd}'|'\u{10000}'..='\u{10ffff}'){
   fail(pos,"ValueError: pptx text outside bounded XML-compatible grammar");}}
  Self{x,y,w,h,text:text.to_owned()}
 }
 fn slide(&self)->String{
  let Self{x,y,w,h,text}=self;
  let mut escaped=String::new();for c in text.chars(){match c{'&'=>escaped.push_str("&amp;"),'<'=>escaped.push_str("&lt;"),'>'=>escaped.push_str("&gt;"),_=>escaped.push(c)}}
  let paragraph=if text.is_empty(){"<a:p/>".to_owned()}else{format!(r#"<a:p><a:r><a:t>{escaped}</a:t></a:r></a:p>"#)};
  format!(r#"<p:sld {NS}><p:cSld><p:spTree>{GROUP}<p:sp><p:nvSpPr><p:cNvPr id="2" name="TextBox 1"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="none"><a:spAutoFit/></a:bodyPr><a:lstStyle/>{paragraph}</p:txBody></p:sp></p:spTree></p:cSld>{CLR_OVERRIDE}</p:sld>"#)
 }
 fn save(&self)->String{
  let slide=self.slide();let master=master();let layout=layout();let theme=theme();
  let parts=[("[Content_Types].xml",TYPES),("_rels/.rels",ROOT_RELS),("ppt/presentation.xml",BOOK),("ppt/_rels/presentation.xml.rels",BOOK_RELS),("ppt/slides/slide1.xml",slide.as_str()),("ppt/slides/_rels/slide1.xml.rels",SLIDE_RELS),("ppt/slideMasters/slideMaster1.xml",master.as_str()),("ppt/slideMasters/_rels/slideMaster1.xml.rels",MASTER_RELS),("ppt/slideLayouts/slideLayout1.xml",layout.as_str()),("ppt/slideLayouts/_rels/slideLayout1.xml.rels",LAYOUT_RELS),("ppt/theme/theme1.xml",theme.as_str())];
  String::from_utf8(super::py_base64::encode(&zip(&parts))).expect("base64 ASCII")
 }
 fn projection(&self)->String{format!("1 1 {} {} {} {} {}",self.x,self.y,self.w,self.h,self.text)}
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
 le32(&mut out,size);le32(&mut out,addr);le16(&mut out,0);debug_assert!(out.len()<=32768);
 out
}
pub fn workflow(x:i128,y:i128,w:i128,h:i128,text:&str,pos:Pos)->(String,String){
 let t=Textbox::new(x,y,w,h,text,pos);(t.projection(),t.save())
}
