"""Pinned netCDF4 1.7.6 semantic reference and genuine canonical NetCDF4 interoperability."""
import argparse,hashlib,io,json,os,pathlib as P,random,stat,struct,subprocess as sp,sys,tempfile,zipfile
PINS={
'netcdf4-1.7.6-cp311-abi3-manylinux_2_28_x86_64.whl':('c451cbce0930cfbc332fb50080eaf7315558d0eb86dec62d6b888d5163d0a60d',35),
'cftime-1.6.7-cp311-abi3-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl':('95f0aadc0528b937223b0ac11b2e0a56b5e9698250b19f7869b0faaec5bcd713',12),
'certifi-2026.11.20-py3-none-any.whl':('7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f',12),
'packaging-26.2-py3-none-any.whl':('5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e',27),
'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl':('704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507',924),
'h5netcdf-1.9.0-py3-none-any.whl':('131c789c9ff42fe824b89ebaa511da2696dfd7a7b1d6a44595b3d96f5ac3cb15',18),
'h5py-3.16.0-cp312-cp312-manylinux_2_28_x86_64.whl':('dfc21898ff025f1e8e67e194965a95a8d4754f452f83454538f98f8a3fcb207e',104),
}
HEAD="import netCDF4\nfrom netCDF4 import Dataset as D\n"
LINES=["f=D('data.nc','w',format='NETCDF4',memory=0)","f.createDimension('x',3)","v=f.createVariable('x','i4',('x',))","v[:]=[-2147483648,-2147483647,2147483647]","v.set_auto_mask(False)","print(v[:].tolist())","blob=f.close()","f=D('data.nc','r',memory=blob)","v=f['x']","v.set_auto_mask(False)","print(v[:].tolist())","f.close()"]
MUTATIONS=[
(0,"f=D('MUST_NOT_EXIST','w',format='NETCDF4',memory=0)"),(0,"f=D('data.nc','w',format='NETCDF4')"),(0,"f=D('data.nc','w',format='NETCDF3_CLASSIC',memory=0)"),(0,"f=D('data.nc','a',format='NETCDF4',memory=0)"),(0,"f=D('data.nc','w',format='NETCDF4',memory=False)"),(0,"f=D('data.nc','w',format='NETCDF4',memory=1)"),(0,"f=D('data.nc','w',format='NETCDF4',memory=None)"),(0,"f=D('data.nc','w',format='NETCDF4',memory=0,diskless=True)"),(0,"f=D('data.nc','w',format='NETCDF4',memory=open('MUST_NOT_EXIST','w'))"),(0,"f=netCDF4.Dataset('data.nc','w',format='NETCDF4',memory=0,persist=True)"),
(1,"f.createDimension('x',0)"),(1,"f.createDimension('x',257)"),(1,"f.createDimension('x',None)"),(1,"f.createDimension('x',-1)"),(1,"f.createDimension('x',True)"),(1,"f.createDimension('y',3)"),(1,"f.createDimension('x',1+2)"),(1,"f.createDimension('x',2)"),
(2,"v=f.createVariable('y','i4',('x',))"),(2,"v=f.createVariable('x','i8',('x',))"),(2,"v=f.createVariable('x','i4',('y',))"),(2,"v=f.createVariable('x','i4',['x'])"),(2,"v=f.createVariable('x','i4',('x','x'))"),(2,"v=f.createVariable('x','i4',('x',),zlib=True)"),(2,"v=f.createVariable('x','i4',('x',),fill_value=False)"),(2,"f=f.createVariable('x','i4',('x',))"),
(3,"v[0]=[1,2,3]"),(3,"v[::2]=[1,2,3]"),(3,"v[:]=[1,2]"),(3,"v[:]=(1,2,3)"),(3,"v[:]=[1]*3"),(3,"v[:]=[True,2,3]"),(3,"v[:]=[1.0,2,3]"),(3,"v[:]=[2147483648,2,3]"),(3,"v[:]=[-2147483649,2,3]"),(3,"v[:]=[--1,2,3]"),(3,"v[:]=[[1],2,3]"),(3,"f[:]=[1,2,3]"),
(4,"v.set_auto_mask(True)"),(4,"v.set_auto_mask(0)"),(4,"v.set_auto_mask(mask=False)"),(4,"f.set_auto_mask(False)"),(4,"print(v[:].tolist())"),
(5,"print(v[:])"),(5,"print(v[0].tolist())"),(5,"print(v[::2].tolist())"),(5,"print(v[:].tolist(1))"),(5,"print(v[:].tolist(),end='')"),(5,"x=print(v[:].tolist())"),(5,"print(f[:].tolist())"),
(6,"f.close()"),(6,"blob=f.close(1)"),(6,"f=f.close()"),(6,"v=f.close()"),(6,"blob=v.close()"),
(7,"f=D('data.nc','r',memory=bytes(blob))"),(7,"f=D('data.nc','w',memory=blob)"),(7,"f=D('other.nc','r',memory=blob)"),(7,"f=D('data.nc','r',memory=blob,format='NETCDF4')"),(7,"g=D('data.nc','r',memory=blob)"),
(8,"v=f['y']"),(8,"w=f['x']"),(8,"v=f['x'][:]"),(8,"v=f.variables['x']"),
(9,"v.set_auto_mask(True)"),(9,"v.set_auto_mask()"),(9,"f.set_auto_mask(False)"),
(10,"print(len(blob))"),(10,"print(v[1:].tolist())"),(10,"print(v[:].tolist(),end='')"),(11,"f.close(1)"),(11,"v.close()"),
]
REJECT=[]
for i,t in MUTATIONS:
 l=LINES[:];l[i]=t;REJECT.append(('\n'.join(l)+'\n',4 if i==1 and t.endswith(',2)') else i+1))
REJECT += [("D('data.nc','w',format='NETCDF4',memory=0)\n",1), ('\n'.join(LINES[:-1])+'\n',1), ('\n'.join(LINES)+'\nprint(1)\n',1), ('\n'.join(LINES)+'\n'+'\n'.join(LINES)+'\nx=1\n',1)]
def group(v,alias=False):
 g=LINES[:];g[1]=f"f.createDimension('x',{len(v)})";g[3]=f"v[:]={v!r}"
 if alias:g[0]="f=netCDF4.Dataset('data.nc','w',memory=0,format='NETCDF4')";g[7]="f=netCDF4.Dataset('data.nc','r',memory=blob)"
 return '\n'.join(g)+'\n'
REFERENCE=r'''import io,sys,pathlib,os,struct,json,netCDF4,numpy as np,h5netcdf,h5py,cftime,packaging,certifi
assert (netCDF4.__version__,netCDF4.__netcdf4libversion__,netCDF4.__hdf5libversion__,np.__version__,cftime.__version__,packaging.__version__,certifi.__version__)==('1.7.6','4.10.1','2.2.0','2.5.5','1.6.7','26.2','2026.11.20')
assert (h5netcdf.__version__,h5py.__version__,h5py.version.hdf5_version)==('1.9.0','3.16.0','2.0.0')
OLD=b'version=2,h5netcdf=1.9.0,hdf5=2.0.0,h5py=3.16.0';NEW=b'version=2,py2rust=0.4,encoding=netcdf4-v0-int32'
FILL=-2147483647

def verify(raw,v):
 with netCDF4.Dataset('data.nc','r',memory=raw) as f:
  assert f.data_model=='NETCDF4' and f.disk_format=='HDF5' and list(f.dimensions)==['x'] and list(f.variables)==['x'] and not f.ncattrs()
  dim=f.dimensions['x']; d=f['x'];assert not dim.isunlimited() and len(dim)==len(v) and d.shape==(len(v),) and d.dimensions==('x',) and d.dtype==np.dtype('int32') and d.endian()=='little' and d.chunking()=='contiguous' and not d.ncattrs()
  assert d[:].tolist()==[None if x==FILL else x for x in v];d.set_auto_mask(False);assert d[:].tolist()==v

action=sys.argv[1]
if action=='direct':
 vs=json.loads(sys.stdin.buffer.read());out=sys.stdout.buffer
 for v in vs:
  f=netCDF4.Dataset('data.nc','w',format='NETCDF4',memory=0);f.createDimension('x',len(v));d=f.createVariable('x','i4',('x',));d[:]=v;d.set_auto_mask(False);assert d[:].tolist()==v;b=f.close();assert isinstance(b,memoryview);verify(b,v)
  b=io.BytesIO()
  with h5netcdf.File(b,'w',libver='earliest',track_order=False) as g:
   g.dimensions['x']=len(v);d=g.create_variable('x',('x',),data=v,dtype='<i4',track_times=False);assert d[:].tolist()==v
  raw=b.getvalue();assert len(raw)==1656+4*len(v) and raw.count(OLD)==1 and raw.index(OLD)==len(raw)-48 and raw[-1:]==b'\0'
  changed=raw.replace(OLD,NEW);verify(changed,v)
  out.write(struct.pack('<II',len(v),len(changed)));out.write(struct.pack('<'+'i'*len(v),*v));out.write(changed)
elif action=='reopen':
 data=sys.stdin.buffer.read();cur=0;count=0
 while cur<len(data):
  n,size=struct.unpack_from('<II',data,cur);cur+=8;v=list(struct.unpack_from('<'+'i'*n,data,cur));cur+=4*n;raw=data[cur:cur+size];cur+=size
  verify(raw,v)
  with h5py.File(io.BytesIO(raw),'r') as g: assert g.attrs['_NCProperties']==NEW and g['x'][:].tolist()==v
  with h5netcdf.File(io.BytesIO(raw),'r') as g: assert g['x'][:].tolist()==v and not g.dimensions['x'].isunlimited()
  count+=1
 print(count)
else:raise AssertionError(action)
assert not pathlib.Path('data.nc').exists()
'''
DIRECT=r'''
use std::io::{Read,Write};
mod py_rt { pub type Pos=(usize,usize); pub fn fail(_:Pos,m:&str)->!{panic!("{}",m)} }
mod py_h5netcdf { include!("PREDECESSOR"); }
mod py_netcdf4 { include!("NATIVE_PATH"); }
fn u32at(a:&[u8],i:usize)->usize { u32::from_le_bytes(a[i..i+4].try_into().unwrap()) as usize }
fn main(){
 let mut all=Vec::new();std::io::stdin().read_to_end(&mut all).unwrap();let mut cur=0;let mut cases=0;let mut cells=0;let mut bytes=0;let mut out=std::io::stdout().lock();
 while cur<all.len(){let start=cur;let n=u32at(&all,cur);let size=u32at(&all,cur+4);cur+=8;let v:Vec<i32>=all[cur..cur+4*n].chunks_exact(4).map(|p|i32::from_le_bytes(p.try_into().unwrap())).collect();cur+=4*n;let expected=&all[cur..cur+size];
 let input=v.iter().map(|&x|x as i128).collect::<Vec<_>>();let encoded=py_netcdf4::encode(&input,(1,1));assert_eq!(&encoded,expected);assert_eq!(py_netcdf4::decode(expected,(1,1)),v);assert_eq!(py_netcdf4::decode(&encoded,(1,1)),v);
 out.write_all(&all[start..cur]).unwrap();out.write_all(&encoded).unwrap();cur+=size;cases+=1;cells+=n;bytes+=size;
 }
 std::panic::set_hook(Box::new(|_|{}));let mut invalid=0;let mut valid_mut=0;
 for n in [1,3,256] {let raw=py_netcdf4::encode(&vec![0;n],(1,1));let end=1400+4*n;
   for i in (0..1400).chain(end..raw.len()){let mut bad=raw.clone();bad[i]^=1;assert!(std::panic::catch_unwind(||py_netcdf4::decode(&bad,(1,1))).is_err());invalid+=1;}
   for i in 1400..end {let mut changed=raw.clone();changed[i]^=0x80;let actual=py_netcdf4::decode(&changed,(1,1));let expected=changed[1400..end].chunks_exact(4).map(|p|i32::from_le_bytes(p.try_into().unwrap())).collect::<Vec<_>>();assert_eq!(actual,expected);valid_mut+=1;}
 }
 for n in [0,1,1655,1656,1657,1659,1661,2681,2684]{let a=vec![0;n];assert!(std::panic::catch_unwind(||py_netcdf4::decode(&a,(1,1))).is_err());invalid+=1;}
 for vals in [vec![2147483648i128],vec![-2147483649i128],vec![0;257],vec![]]{assert!(std::panic::catch_unwind(||py_netcdf4::encode(&vals,(1,1))).is_err());invalid+=1;}
 eprintln!("{} {} {} {} {}",cases,cells,bytes,invalid,valid_mut);
}
'''
def run(args,cwd,env=None,data=None):return sp.run(list(map(str,args)),cwd=cwd,env=env,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=240)
def main():
 p=argparse.ArgumentParser();p.add_argument('--wheel-dir',required=True,type=P.Path);p.add_argument('--rustc',required=True);p.add_argument('--converter',type=P.Path,default=P.Path(__file__).resolve().parents[1]/'py2rust.py');a=p.parse_args()
 conv=a.converter.resolve();native=conv.parent/'native/netcdf4.rs';previous=conv.parent/'native/h5netcdf.rs';rng=random.Random(267);dig=hashlib.sha256();stats={'cases':0,'valid_bins':0,'atomic':0,'unused':0}
 with tempfile.TemporaryDirectory(prefix='aor-netcdf4-conformance-') as tmp:
  d=P.Path(tmp);ref=d/'pinned';ref.mkdir()
  for name,(pin,n) in PINS.items():
   path=a.wheel_dir/name;assert hashlib.sha256(path.read_bytes()).hexdigest()==pin
   with zipfile.ZipFile(path) as z:
    count=0
    for m in z.infolist():
     f=P.PurePosixPath(m.filename);assert not f.is_absolute() and '..' not in f.parts and not stat.S_ISLNK(m.external_attr>>16)
     if m.is_dir():continue
     target=ref/f;target.parent.mkdir(parents=True,exist_ok=True);assert not target.exists();payload=z.read(m);target.write_bytes(payload);assert target.read_bytes()==payload;count+=1
    assert count==n
  env=dict(os.environ,PYTHONPATH=str(ref),PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1');native_env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  verifier=d/'verify.py';verifier.write_text(REFERENCE)
  direct_values=[]
  for n in range(1,257):direct_values.extend([([-2147483648,-2147483647,0,2147483647,1,-1]*43)[:n],[rng.randrange(-2147483648,2147483648) for _ in range(n)]])
  refbytes=run([sys.executable,'-S','-B',verifier,'direct'],d,env,json.dumps(direct_values).encode());assert refbytes.returncode==0,refbytes.stderr
  direct=d/'direct.rs';direct.write_text(DIRECT.replace('NATIVE_PATH',str(native)).replace('PREDECESSOR',str(previous)));direct_out=[];reopened_files=0
  for opt in ([],['-O']):
   binary=d/'direct';b=run([a.rustc,'--edition=2021','-Awarnings',*opt,direct,'-o',binary],d);assert b.returncode==0,b.stderr
   q=run([binary],d,native_env,refbytes.stdout);assert q.returncode==0 and q.stdout==refbytes.stdout,(q.stdout[-200:],q.stderr);direct_out.append(q.stderr)
   z=run([sys.executable,'-S','-B',verifier,'reopen'],d,env,q.stdout);assert z.returncode==0 and z.stdout==b'512\n',z.stderr;reopened_files+=512
  assert direct_out[0]==direct_out[1]
  source_values=[[0],[-2147483648,-2147483647,2147483647],list(range(256))]+[[rng.randrange(-2147483648,2147483648) for _ in range(rng.randint(1,48))] for _ in range(40)]
  src=d/'input.py';rust=d/'test.rs';binary=d/'test'
  for start in range(0,len(source_values),6):
   subset=source_values[start:start+6];src.write_text(HEAD+''.join(group(v,i%2==0) for i,v in enumerate(subset)))
   expected=run([sys.executable,'-S','-B',src],d,env);assert expected.returncode==0 and not expected.stderr,expected.stderr
   tr=run([sys.executable,conv,src,'-o',rust],d);assert tr.returncode==0,tr.stderr;data=rust.read_bytes();assert b'py_netcdf4::encode' in data and b'py_netcdf4::decode' in data and b'mod py_h5netcdf' in data
   src.unlink()
   for opt in ([],['-O']):
    z=run([a.rustc,'--edition=2021','-Awarnings',*opt,rust,'-o',binary],d);assert z.returncode==0,z.stderr
    result=run([binary],d,native_env);assert result.returncode==0 and result.stdout==expected.stdout and not result.stderr,(result.stdout,result.stderr);dig.update(result.stdout);stats['valid_bins']+=1
   stats['cases']+=len(subset)
  for body,line in REJECT:
   src.write_text(HEAD+body)
   for mode in ('stdout','fresh','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'old\x00')
    tr=run([sys.executable,conv,src]+([] if mode=='stdout' else ['-o',rust]),d)
    assert tr.returncode!=0 and not tr.stdout and f':{line+HEAD.count(chr(10))}:'.encode() in tr.stderr,(body,line,tr.stderr)
    assert (rust.read_bytes()==b'old\x00' if mode=='existing' else not rust.exists()) and not (d/'MUST_NOT_EXIST').exists();stats['atomic']+=1
  src.write_text('print(1)\n');a1=run([sys.executable,conv,src],d);src.write_text(HEAD+'print(1)\n');a2=run([sys.executable,conv,src],d);assert a1.returncode==a2.returncode==0 and a1.stdout==a2.stdout and b'mod py_netcdf4' not in a2.stdout and b'mod py_h5netcdf' not in a2.stdout;stats['unused']=1
  assert not (d/'data.nc').exists()
  print(json.dumps({**stats,'source_stdout_sha256':dig.hexdigest(),'actual_netcdf4_reopened_files':reopened_files,'direct_stdout':direct_out[0].decode().strip(),'direct_fixture_sha256':hashlib.sha256(refbytes.stdout).hexdigest()}))
if __name__=='__main__':main()
