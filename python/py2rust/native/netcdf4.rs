// Bounded genuine NetCDF4/HDF5 v0 coordinate file; reuse the independently
// derived h5netcdf structural codec. Provenance identifies Py2Rust itself.
// https://docs.unidata.ucar.edu/netcdf-c/current/file_format_specifications.html
// https://docs.unidata.ucar.edu/netcdf-c/4.10.0/attribute_conventions.html
use super::py_rt::{fail,Pos};
use super::py_h5netcdf;
const MIN_SIZE:usize=1660;
const MAX_SIZE:usize=2680;
const BASE:usize=1656;
const PROVENANCE_TAIL:usize=48;
const OLD:&[u8;47]=b"version=2,h5netcdf=1.9.0,hdf5=2.0.0,h5py=3.16.0";
const NEW:&[u8;47]=b"version=2,py2rust=0.4,encoding=netcdf4-v0-int32";
fn provenance_offset(blob:&[u8],pos:Pos)->usize {
    if !(MIN_SIZE..=MAX_SIZE).contains(&blob.len()) || (blob.len()-BASE)%4!=0 {
        fail(pos,"netCDF4: invalid canonical coordinate file size");
    }
    blob.len()-PROVENANCE_TAIL
}
pub fn encode(values:&[i128],pos:Pos)->Vec<u8> {
    if !(1..=256).contains(&values.len()) || values.iter().any(|&v|i32::try_from(v).is_err()) {
        fail(pos,"netCDF4: input outside bounded fixed int32 coordinate variable");
    }
    let mut blob=py_h5netcdf::encode(values,pos);
    let p=provenance_offset(&blob,pos);
    if &blob[p..p+47]!=OLD || blob[p+47]!=0 {
        fail(pos,"netCDF4: unexpected canonical encoder provenance");
    }
    blob[p..p+47].copy_from_slice(NEW);
    blob
}
pub fn decode(blob:&[u8],pos:Pos)->Vec<i32> {
    let p=provenance_offset(blob,pos);
    if &blob[p..p+47]!=NEW || blob[p+47]!=0 {
        fail(pos,"netCDF4: invalid canonical coordinate file provenance");
    }
    // Bounded copy only after strict length and exact profile verification.
    let mut normalized=blob.to_vec();
    normalized[p..p+47].copy_from_slice(OLD);
    // Remaining complete canonical metadata checked by predecessor; no offsets
    // or dimensions from untrusted input followed. Payload remains unrestricted i32.
    py_h5netcdf::decode(&normalized,pos)
}
pub fn list_text(values:&[i32])->String {py_h5netcdf::list_text(values)}
