// Independent canonical NetCDF4/HDF5 v0 structure (no fixture template, I/O or FFI).
// HDF5 format: https://support.hdfgroup.org/documentation/hdf5/latest/_f_m_t4.html
// NetCDF4 dimension scales: https://docs.unidata.ucar.edu/netcdf-c/current/file_format_specifications.html
use super::py_rt::{fail,Pos};
const ROOT:usize=96;
const TREE:usize=136;
const HEAP:usize=680;
const HEAP_DATA:usize=712;
const OBJ:usize=800;
const SNOD:usize=1072;
const RAW:usize=1400;
const TAIL:usize=256;
const LIMIT:usize=256;
const UNDEF:u64=u64::MAX;
fn put(out:&mut [u8],at:usize,data:&[u8]){out[at..at+data.len()].copy_from_slice(data);}
fn u16le(out:&mut [u8],at:usize,v:u16){put(out,at,&v.to_le_bytes());}
fn u32le(out:&mut [u8],at:usize,v:u32){put(out,at,&v.to_le_bytes());}
fn u64le(out:&mut [u8],at:usize,v:u64){put(out,at,&v.to_le_bytes());}
fn obj(out:&mut [u8],at:usize,n:u16,chunk:u32){out[at]=1;u16le(out,at+2,n);u32le(out,at+4,1);u32le(out,at+8,chunk);}
fn msg(out:&mut [u8],at:usize,id:u16,size:u16,flags:u8){u16le(out,at,id);u16le(out,at+2,size);out[at+4]=flags;}
fn continuation(out:&mut [u8],at:usize,addr:usize,size:usize){msg(out,at,0x10,16,0);u64le(out,at+8,addr as u64);u64le(out,at+16,size as u64);}
fn symbols(out:&mut [u8],at:usize){msg(out,at,0x11,16,0);u64le(out,at+8,TREE as u64);u64le(out,at+16,HEAP as u64);}
fn int32_type()->[u8;12]{let mut v=[0;12];v[0]=0x10;v[1]=0x08;u32le(&mut v,4,4);u16le(&mut v,10,32);v}
fn fixed_string_type(size:usize,nullpad:bool)->[u8;8]{let mut v=[0;8];v[0]=0x13;v[1]=u8::from(nullpad);u32le(&mut v,4,size as u32);v}
fn scalar_space()->[u8;8]{[1,0,0,0,0,0,0,0]}
fn vector_space(n:usize)->[u8;24]{let mut v=[0;24];v[0]=1;v[1]=1;v[2]=1;u64le(&mut v,8,n as u64);u64le(&mut v,16,n as u64);v}
fn align8(n:usize)->usize{(n+7)&!7}
fn attr(out:&mut [u8],at:usize,name:&[u8],dt:&[u8],ds:&[u8],data:&[u8])->usize{
    // Version 1 attribute message: null-terminated name, separately padded datatype,
    // dataspace and data. Attributes are scalar or rank-one, no variable lengths.
    let nl=name.len()+1;let size=8+align8(nl)+align8(dt.len())+align8(ds.len())+align8(data.len());
    msg(out,at,0x0c,size as u16,0);let a=at+8;out[a]=1;
    u16le(out,a+2,nl as u16);u16le(out,a+4,dt.len() as u16);u16le(out,a+6,ds.len() as u16);
    let mut p=a+8;put(out,p,name);p+=align8(nl);put(out,p,dt);p+=align8(dt.len());put(out,p,ds);p+=align8(ds.len());put(out,p,data);
    at+8+size
}
fn canonical(n:usize)->Vec<u8>{
    debug_assert!((1..=LIMIT).contains(&n));let after=RAW+4*n;let root_cont=after+136;
    let mut out=vec![0;after+TAIL];
    // Superblock v0, root symbol-table cache, group B-tree/heap.
    put(&mut out,0,b"\x89HDF\r\n\x1a\n");out[13]=8;out[14]=8;
    u16le(&mut out,16,4);u16le(&mut out,18,16);u64le(&mut out,32,UNDEF);u64le(&mut out,40,(after+TAIL) as u64);u64le(&mut out,48,UNDEF);
    u64le(&mut out,64,ROOT as u64);u32le(&mut out,72,1);u64le(&mut out,80,TREE as u64);u64le(&mut out,88,HEAP as u64);
    obj(&mut out,ROOT,3,24);continuation(&mut out,ROOT+16,root_cont,120);
    put(&mut out,TREE,b"TREE");u16le(&mut out,TREE+6,1);u64le(&mut out,TREE+8,UNDEF);u64le(&mut out,TREE+16,UNDEF);u64le(&mut out,TREE+32,SNOD as u64);u64le(&mut out,TREE+40,8);
    put(&mut out,HEAP,b"HEAP");u64le(&mut out,HEAP+8,88);u64le(&mut out,HEAP+16,16);u64le(&mut out,HEAP+24,HEAP_DATA as u64);
    put(&mut out,HEAP_DATA+8,b"x");u64le(&mut out,HEAP_DATA+16,1);u64le(&mut out,HEAP_DATA+24,72);
    put(&mut out,SNOD,b"SNOD");out[SNOD+4]=1;u16le(&mut out,SNOD+6,1);u64le(&mut out,SNOD+8,8);u64le(&mut out,SNOD+16,OBJ as u64);
    // One fixed rank-one contiguous coordinate variable. Coordinate scale supplies dimension x.
    obj(&mut out,OBJ,10,256);msg(&mut out,OBJ+16,1,24,0);put(&mut out,OBJ+24,&vector_space(n));
    msg(&mut out,OBJ+48,3,16,1);put(&mut out,OBJ+56,&int32_type());
    msg(&mut out,OBJ+72,5,8,1);put(&mut out,OBJ+80,&[2,2,2,1]);
    msg(&mut out,OBJ+88,8,24,0);put(&mut out,OBJ+96,&[3,1]);u64le(&mut out,OBJ+98,RAW as u64);u64le(&mut out,OBJ+106,(4*n) as u64);
    let p=attr(&mut out,OBJ+120,b"_Netcdf4Dimid",&int32_type(),&scalar_space(),&0i32.to_le_bytes());
    let p=attr(&mut out,p,b"CLASS",&fixed_string_type(16,false),&scalar_space(),b"DIMENSION_SCALE\0");
    debug_assert_eq!(p,OBJ+240);continuation(&mut out,p,after,136);
    let p=attr(&mut out,after,b"NAME",&fixed_string_type(2,false),&scalar_space(),b"x\0");
    let p=attr(&mut out,p,b"_Netcdf4Coordinates",&int32_type(),&vector_space(1),&0i32.to_le_bytes());debug_assert_eq!(p,root_cont);
    symbols(&mut out,root_cont);
    // Reference-compatible NetCDF4 provenance attribute for this pinned layout profile.
    let profile=b"version=2,h5netcdf=1.9.0,hdf5=2.0.0,h5py=3.16.0";
    let p=attr(&mut out,root_cont+24,b"_NCProperties",&fixed_string_type(profile.len(),true),&scalar_space(),profile);
    debug_assert_eq!(p,out.len());out
}
pub fn encode(values:&[i128],pos:Pos)->Vec<u8>{
    if !(1..=LIMIT).contains(&values.len()) || values.iter().any(|&v|i32::try_from(v).is_err()){fail(pos,"h5netcdf: input outside bounded fixed int32 coordinate variable");}
    let mut out=canonical(values.len());
    for (i,&v) in values.iter().enumerate(){put(&mut out,RAW+4*i,&(v as i32).to_le_bytes());}out
}
pub fn decode(blob:&[u8],pos:Pos)->Vec<i32>{
    if blob.len()<RAW+TAIL+4 || blob.len()>RAW+TAIL+4*LIMIT || (blob.len()-RAW-TAIL)%4!=0 {fail(pos,"h5netcdf: invalid canonical NetCDF4 size");}
    let n=(blob.len()-RAW-TAIL)/4;let end=RAW+4*n;let check=canonical(n);
    // Only the canonical structure is recognized; never follow untrusted offsets.
    if blob[..RAW]!=check[..RAW] || blob[end..]!=check[end..]{fail(pos,"h5netcdf: invalid canonical NetCDF4 metadata");}
    blob[RAW..end].chunks_exact(4).map(|p|i32::from_le_bytes([p[0],p[1],p[2],p[3]])).collect()
}
pub fn list_text(values:&[i32])->String{format!("[{}]",values.iter().map(|n|n.to_string()).collect::<Vec<_>>().join(", "))}
