"""Pinned h5py 3.16.0 canonical HDF5 format, synthetic CPython vs actual Rust."""
import argparse,base64,hashlib,io,json,os,pathlib as P,random,stat,struct,subprocess as sp,sys,tempfile,zipfile
PINS={
'h5py-3.16.0-cp312-cp312-manylinux_2_28_x86_64.whl':('dfc21898ff025f1e8e67e194965a95a8d4754f452f83454538f98f8a3fcb207e',104),
'numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl':('704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507',924),
}
HEAD="import io\nfrom io import BytesIO as B\nimport h5py\nfrom h5py import File as F\nimport base64\nfrom base64 import b64encode as E\n"
LINES=["b=B()", "f=F(b,'w',libver='earliest')", "d=f.create_dataset('data',data=[-2147483648,0,2147483647],dtype='<i4',track_times=False)", "print(d[:].tolist())", "f.close()", "print(E(b.getvalue()).decode('ascii'))", "f=F(b,'r',libver='earliest')", "print(f['data'][:].tolist())", "f.close()"]
# each replacement has expected body-relative line, including guard group count path at first File
MUTATIONS=[
(0,"b=B(b'x')"),(0,"b=B(open('MUST_NOT_EXIST','w'))"),(0,"b=io.StringIO()"),
(1,"f=F('MUST_NOT_EXIST','w',libver='earliest')"),(1,"f=F(b,'w')"),(1,"f=F(b,'a',libver='earliest')"),(1,"f=F(b,'w',libver='latest')"),(1,"f=F(b,'w',libver='earliest',driver='core')"),(1,"f=F(b,mode='w',libver='earliest')"),(1,"b=F(b,'w',libver='earliest')"),
(2,"d=f.create_dataset('other',data=[1],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[1],dtype='<i4',track_times=False,chunks=True)"),(2,"d=f.create_dataset('data',data=[1],dtype='<i4',track_times=False,compression='gzip')"),(2,"d=f.create_dataset('data',data=[1],dtype='<i4',track_times=False,external=['MUST_NOT_EXIST'])"),(2,"d=f.create_dataset('data',data=[1],dtype='<i4')"),(2,"d=f.create_dataset('data',data=[1],dtype='<i4',track_times=True)"),(2,"d=f.create_dataset('data',data=[1],dtype='>i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[1],dtype='int32',track_times=False)"),(2,"d=f.create_dataset('data',data=[1],dtype='<i8',track_times=False)"),
(2,"d=f.create_dataset('data',data=([1]),dtype='<i4',track_times=0)"),(2,"d=f.create_dataset('data',data=[True],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[1.0],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[2147483648],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[-2147483649],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[--1],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[[1]],dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=[1]*2,dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=(1,),dtype='<i4',track_times=False)"),(2,"d=f.create_dataset('data',data=["+','.join(['0']*257)+"],dtype='<i4',track_times=False)"),(2,"f=f.create_dataset('data',data=[1],dtype='<i4',track_times=False)"),
(3,"print(d[:])"),(3,"print(d[0].tolist())"),(3,"print(d[::2].tolist())"),(3,"print(d[:].tolist(1))"),(3,"print(d[:].tolist(),end='')"),(3,"x=print(d[:].tolist())"),(3,"print(b[:].tolist())"),
(4,"f.close(1)"),(4,"d.close()"),(5,"print(E(b.getvalue()).decode('utf-8'))"),(5,"print(E(b.getvalue()).decode())"),(5,"print(E(b.getvalue(1)).decode('ascii'))"),(5,"print(len(b.read()))"),(5,"print(len(b.getvalue()),end='')"),(5,"print(len(b.getvalue(1)))"),(5,"print(E(b.getvalue()).decode('ascii'),end='')"),
(6,"f=F(b,'w',libver='earliest')"),(6,"f=F(b,'r',libver='latest')"),(6,"g=F(b,'r',libver='earliest')"),(6,"f=F(B(b'x'),'r',libver='earliest')"),(7,"print(f['other'][:].tolist())"),(7,"print(f['data'][0:1].tolist())"),(7,"print(f['data'].tolist())"),(7,"print(f['data'][:].tolist(),end='')"),(8,"f.close(1)"),(8,"b.close()"),
]
REJECT=[]
for i,t in MUTATIONS:
    l=LINES[:];l[i]=t;REJECT.append(('\n'.join(l)+'\n',i+1))
REJECT += [('F(b,\'w\',libver=\'earliest\')\n',1), ('\n'.join(LINES[:-1])+'\n',2), ('\n'.join(LINES)+'\nprint(1)\n',2), ('\n'.join(LINES)+'\n'+'\n'.join(LINES)+'\n'+'print(1)\n',2), ('\n'.join(LINES)+'\n'+'\n'.join(LINES)+'\n'+'x=1\n',2)]

def group(v,b64=True,aliases=False):
    g=LINES[:];g[2]=f"d=f.create_dataset('data',data={v!r},dtype='<i4',track_times=False)"
    if not b64:g[5]='print(len(b.getvalue()))'
    if aliases:
        g[0]='b=io.BytesIO()';g[1]="f=h5py.File(b,'w',libver='earliest')";g[6]="f=h5py.File(b,'r',libver='earliest')"
        if b64:g[5]="print(base64.b64encode(b.getvalue()).decode('ascii'))"
    return '\n'.join(g)+'\n'

# Verifier source executed only on bounded synthetic values, never submitted source from users.
REFERENCE='''import io,sys,h5py,numpy as np,struct,json,base64
assert h5py.__version__=='3.16.0' and np.__version__=='2.5.5' and h5py.version.hdf5_version=='2.0.0'
cmd=sys.argv[1]
if cmd=='direct':
 vs=json.loads(sys.stdin.buffer.read());out=sys.stdout.buffer
 for v in vs:
  b=io.BytesIO()
  with h5py.File(b,'w',libver='earliest') as f:
   ds=f.create_dataset('data',data=v,dtype='<i4',track_times=False);assert ds[:].tolist()==v
  raw=b.getvalue()
  assert len(raw)==1400+4*len(v)
  out.write(struct.pack('<II',len(v),len(raw)));out.write(struct.pack('<'+'i'*len(v),*v));out.write(raw)
else:
 for line in sys.stdin.buffer:
  v,raw=json.loads(line);b=io.BytesIO(base64.b64decode(raw,validate=True))
  with h5py.File(b,'r',libver='earliest') as f:
   d=f['data'];assert list(f.keys())==['data'] and d[:].tolist()==v and d.dtype.str=='<i4' and d.shape==(len(v),) and d.chunks is None and d.compression is None
'''
# Direct runtime proof: all reference files equal; decode reference bytes, mutate metadata and sizes.
DIRECT=r'''
use std::io::Read;
mod py_rt { pub type Pos=(i32,i32); pub fn fail(_:Pos,m:&str)->!{panic!("{}",m)} }
mod py_h5py { include!("NATIVE_PATH"); }
fn u32at(a:&[u8],i:usize)->usize { u32::from_le_bytes(a[i..i+4].try_into().unwrap()) as usize }
fn main(){
 let mut all=Vec::new();std::io::stdin().read_to_end(&mut all).unwrap();let mut cur=0;let mut cases=0;let mut cells=0;let mut bytes=0;
 while cur<all.len(){let n=u32at(&all,cur);let size=u32at(&all,cur+4);cur+=8;let v:Vec<i32>=all[cur..cur+4*n].chunks_exact(4).map(|p|i32::from_le_bytes(p.try_into().unwrap())).collect();cur+=4*n;let expected=&all[cur..cur+size];cur+=size;
  let input=v.iter().map(|&x|x as i128).collect::<Vec<_>>();let encoded=py_h5py::encode(&input,(1,1));assert_eq!(&encoded,expected);assert_eq!(py_h5py::decode(expected,(1,1)),v);assert_eq!(py_h5py::decode(&encoded,(1,1)),v);cases+=1;cells+=n;bytes+=size;
 }
 std::panic::set_hook(Box::new(|_|{}));let raw=py_h5py::encode(&[0,1,-1],(1,1));let mut invalid=0;
 for i in 0..1400 {let mut bad=raw.clone();bad[i]^=1;assert!(std::panic::catch_unwind(||py_h5py::decode(&bad,(1,1))).is_err());invalid+=1;}
 for n in [0,1,1399,1401,raw.len()-1,2425,2428]{let a=vec![0;n];assert!(std::panic::catch_unwind(||py_h5py::decode(&a,(1,1))).is_err());invalid+=1;}
 for vals in [vec![2147483648i128],vec![-2147483649i128],vec![0;257]]{assert!(std::panic::catch_unwind(||py_h5py::encode(&vals,(1,1))).is_err());invalid+=1;}
 println!("{} {} {} {}",cases,cells,bytes,invalid);
}
'''
def run(args,cwd,env=None,data=None):return sp.run(list(map(str,args)),cwd=cwd,env=env,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=240)
def main():
 p=argparse.ArgumentParser();p.add_argument('--wheel-dir',required=True,type=P.Path);p.add_argument('--rustc',required=True);p.add_argument('--converter',type=P.Path,default=P.Path(__file__).resolve().parents[1]/'py2rust.py');a=p.parse_args()
 conv=a.converter.resolve();native=conv.parent/'native/h5py.rs';rng=random.Random(265);dig=hashlib.sha256();stats={'cases':0,'valid_bins':0,'atomic':0,'unused':0}
 with tempfile.TemporaryDirectory(prefix='aor-h5py-conformance-') as tmp:
  d=P.Path(tmp);ref=d/'pinned';ref.mkdir()
  for name,(pin,n) in PINS.items():
   path=a.wheel_dir/name;assert hashlib.sha256(path.read_bytes()).hexdigest()==pin
   with zipfile.ZipFile(path) as z:
    count=0
    for m in z.infolist():
     f=P.PurePosixPath(m.filename);assert not f.is_absolute() and '..' not in f.parts and not stat.S_ISLNK(m.external_attr>>16)
     if m.is_dir():continue
     target=ref/f;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(m));count+=1
    assert count==n
  env=dict(os.environ,PYTHONPATH=str(ref),PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1');native_env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  verifier=d/'verify.py';verifier.write_text(REFERENCE)
  direct_values=[]
  for n in range(257):
   direct_values.extend([[0]*n,[(-2147483648 if i%2==0 else 2147483647) for i in range(n)],[rng.randrange(-2147483648,2147483648) for _ in range(n)]])
  refbytes=run([sys.executable,'-S',verifier,'direct'],d,env,json.dumps(direct_values).encode());assert refbytes.returncode==0 and not refbytes.stderr,refbytes.stderr
  direct=d/'direct.rs';direct.write_text(DIRECT.replace('NATIVE_PATH',str(native).replace('\\','\\\\')))
  direct_out=[]
  for opt in ([],['-O']):
   exe=d/'direct';built=run([a.rustc,'--edition=2021','-Awarnings',*opt,direct,'-o',exe],d);assert built.returncode==0,built.stderr
   got=run([exe],d,native_env,refbytes.stdout);assert got.returncode==0 and not got.stderr,got.stderr
   direct_out.append(got.stdout)
  assert direct_out[0]==direct_out[1] and direct_out[0]==f'{len(direct_values)} {sum(map(len,direct_values))} {sum(1400+4*len(v) for v in direct_values)} 1410\n'.encode(),direct_out
  values=[[],[0],[1,-1],[-2147483648,2147483647],list(range(256))]+[direct_values[3*n+2] for n in [2,3,7,8,15,16,31,32,63,64,127,128,255,256]]
  for i in range(24):values.append([rng.randrange(-2147483648,2147483648) for _ in range(rng.randrange(257))])
  src=d/'input.py';rust=d/'input.rs';exe=d/'run';verify_lines=[]
  for start in range(0,len(values),6):
   group_values=values[start:start+6];text=HEAD+''.join(group(v,i%3!=0,i%2==0) for i,v in enumerate(group_values));src.write_text(text)
   reference=run([sys.executable,'-S',src],d,env);assert reference.returncode==0 and not reference.stderr,reference.stderr
   tr=run([sys.executable,conv,src,'-o',rust],d);assert tr.returncode==0 and not tr.stdout,tr.stderr
   generated=rust.read_bytes();assert b'mod py_h5py' in generated and b'py_h5py::encode' in generated and b'py_h5py::decode' in generated
   for opt in ([],['-O']):
    c=run([a.rustc,'--edition=2021','-Awarnings',*opt,rust,'-o',exe],d);assert c.returncode==0,c.stderr
    result=run([exe],d,native_env);assert (result.returncode,result.stdout,result.stderr)==(0,reference.stdout,b''),(result.returncode,result.stderr);stats['valid_bins']+=1
    dig.update(result.stdout)
    lines=result.stdout.decode('ascii').splitlines();assert len(lines)==3*len(group_values)
    for i,v in enumerate(group_values):
     assert lines[3*i]==lines[3*i+2]==repr(v)
     if i%3:verify_lines.append(json.dumps([v,lines[3*i+1]])+'\n')
     else:assert lines[3*i+1]==str(1400+4*len(v))
   stats['cases']+=len(group_values)
  reopened=run([sys.executable,'-S',verifier,'verify'],d,env,''.join(verify_lines).encode());assert reopened.returncode==0 and not reopened.stderr,reopened.stderr
  for body,line in REJECT:
   src.write_text(HEAD+body)
   for mode in ('stdout','fresh','existing'):
    rust.unlink(missing_ok=True)
    if mode=='existing':rust.write_bytes(b'old\x00')
    r=run([sys.executable,conv,src,*([] if mode=='stdout' else ['-o',rust])],d)
    assert r.returncode!=0 and r.stderr and not r.stdout and f':{line+HEAD.count(chr(10))}:'.encode() in r.stderr,(body,r.stderr)
    assert (rust.read_bytes()==b'old\x00' if mode=='existing' else not rust.exists()) and not (d/'MUST_NOT_EXIST').exists();stats['atomic']+=1
  src.write_text('print(1)\n');a1=run([sys.executable,conv,src],d);src.write_text(HEAD+'print(1)\n');a2=run([sys.executable,conv,src],d)
  assert a1.returncode==a2.returncode==0 and a1.stdout==a2.stdout and b'mod py_h5py' not in a2.stdout;stats['unused']=1
  print(json.dumps({**stats,'source_stdout_sha256':dig.hexdigest(),'actual_h5py_reopened_files':len(verify_lines),'direct_stdout':direct_out[0].decode().strip(),'direct_fixture_sha256':hashlib.sha256(refbytes.stdout).hexdigest()}))
if __name__=='__main__':main()
