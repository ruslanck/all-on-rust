// Independent serialization of HDF5 v0, one contiguous
// signed int32 dataset named data. No copied fixture, general parser, I/O or FFI.
// Specification: https://support.hdfgroup.org/documentation/hdf5/latest/_f_m_t4.html
use super::py_rt::{fail,Pos};
const ROOT:usize=96;
const TREE:usize=136;
const HEAP:usize=680;
const HEAP_DATA:usize=712;
const OBJ:usize=800;
const SNOD:usize=1072;
const RAW:usize=1400;
const LIMIT:usize=256;
const UNDEF:u64=u64::MAX;
fn put(out:&mut [u8], at:usize, data:&[u8]) {out[at..at+data.len()].copy_from_slice(data);}
fn u16le(out:&mut [u8],at:usize,value:u16){put(out,at,&value.to_le_bytes());}
fn u32le(out:&mut [u8],at:usize,value:u32){put(out,at,&value.to_le_bytes());}
fn u64le(out:&mut [u8],at:usize,value:u64){put(out,at,&value.to_le_bytes());}
fn obj(out:&mut [u8],at:usize,n:u16,chunk:u32){out[at]=1;u16le(out,at+2,n);u32le(out,at+4,1);u32le(out,at+8,chunk);}
fn msg(out:&mut [u8],at:usize,id:u16,size:u16,flags:u8){u16le(out,at,id);u16le(out,at+2,size);out[at+4]=flags;}
fn canonical_header(n:usize)->Vec<u8>{
    debug_assert!(n<=LIMIT);
    let mut out=vec![0;RAW];
    // Level 0: superblock v0, 8-byte addresses and lengths.
    put(&mut out,0,b"\x89HDF\r\n\x1a\n");
    out[13]=8;out[14]=8;
    u16le(&mut out,16,4);u16le(&mut out,18,16);
    u64le(&mut out,32,UNDEF);u64le(&mut out,40,(RAW+4*n) as u64);u64le(&mut out,48,UNDEF);
    // Root group symbol-table cache: header, B-tree, local heap.
    u64le(&mut out,64,ROOT as u64);u32le(&mut out,72,1);
    u64le(&mut out,80,TREE as u64);u64le(&mut out,88,HEAP as u64);
    obj(&mut out,ROOT,1,24);msg(&mut out,ROOT+16,0x11,16,0);
    u64le(&mut out,ROOT+24,TREE as u64);u64le(&mut out,ROOT+32,HEAP as u64);
    // Level 1: v1 B-tree group leaf, one symbol-table node; no siblings.
    put(&mut out,TREE,b"TREE");u16le(&mut out,TREE+6,1);
    u64le(&mut out,TREE+8,UNDEF);u64le(&mut out,TREE+16,UNDEF);
    u64le(&mut out,TREE+32,SNOD as u64);u64le(&mut out,TREE+40,8);
    // Local heap v0; 88 bytes, name at offset 8, free block at offset16.
    put(&mut out,HEAP,b"HEAP");u64le(&mut out,HEAP+8,88);
    u64le(&mut out,HEAP+16,16);u64le(&mut out,HEAP+24,HEAP_DATA as u64);
    put(&mut out,HEAP_DATA+8,b"data");u64le(&mut out,HEAP_DATA+16,1);
    u64le(&mut out,HEAP_DATA+24,72);
    // Level 2: v1 data object, five aligned header messages.
    obj(&mut out,OBJ,5,256);
    msg(&mut out,OBJ+16,0x01,24,0); // rank-one fixed dataspace + maxdim
    put(&mut out,OBJ+24,&[1,1,1]);u64le(&mut out,OBJ+32,n as u64);u64le(&mut out,OBJ+40,n as u64);
    msg(&mut out,OBJ+48,0x03,16,1); // fixed-point signed little-endian 32-bit type
    put(&mut out,OBJ+56,&[0x10,0x08]);u32le(&mut out,OBJ+60,4);u16le(&mut out,OBJ+66,32);
    msg(&mut out,OBJ+72,0x05,8,1); // v2 default fill, late allocation, ifset
    put(&mut out,OBJ+80,&[2,2,2,1]);
    msg(&mut out,OBJ+88,0x08,24,0); // v3 contiguous layout
    put(&mut out,OBJ+96,&[3,1]);u64le(&mut out,OBJ+98,if n==0{UNDEF}else{RAW as u64});
    u64le(&mut out,OBJ+106,(4*n) as u64);
    msg(&mut out,OBJ+120,0,144,0); // NIL header padding
    // Level 1 symbol table leaf with one dataset name and object address.
    put(&mut out,SNOD,b"SNOD");out[SNOD+4]=1;u16le(&mut out,SNOD+6,1);
    u64le(&mut out,SNOD+8,8);u64le(&mut out,SNOD+16,OBJ as u64);
    out
}
pub fn encode(values:&[i128],pos:Pos)->Vec<u8>{
    if values.len()>LIMIT || values.iter().any(|&v|i32::try_from(v).is_err()){
        fail(pos,"h5py: input outside bounded int32 dataset subset");
    }
    let mut out=canonical_header(values.len());
    for &v in values {out.extend_from_slice(&(v as i32).to_le_bytes());}
    out
}
pub fn decode(blob:&[u8],pos:Pos)->Vec<i32>{
    // This parser recognizes only the exact independently defined canonical profile.
    // Reject malformed size before allocating; never follow untrusted offsets.
    if blob.len()<RAW || blob.len()>RAW+4*LIMIT || (blob.len()-RAW)%4!=0 {
        fail(pos,"h5py: invalid canonical HDF5 size");
    }
    let n=(blob.len()-RAW)/4;
    if blob[..RAW]!=canonical_header(n)[..] {fail(pos,"h5py: invalid canonical HDF5 metadata");}
    blob[RAW..].chunks_exact(4).map(|a|i32::from_le_bytes([a[0],a[1],a[2],a[3]])).collect()
}
pub fn list_text(values:&[i32])->String {
    format!("[{}]",values.iter().map(|n|n.to_string()).collect::<Vec<_>>().join(", "))
}
