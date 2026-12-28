"""Offline semantic ABI interoperability with pinned numcodecs 0.17.1."""
import argparse, ast, base64, hashlib, importlib.metadata, json, pathlib as P, random, re, stat, struct, subprocess as sp, sys, tempfile, zipfile, zlib

H=lambda b:hashlib.sha256(b).hexdigest()
PINS=[
 ("numcodecs", "0.17.1", "numcodecs-0.17.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl", "8e3c08f6f4074eb92b3312efbf293afbbae5697d6b9d009435671a3a18e22ba5",47,3476385),
 ("numpy","2.5.5","numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl","704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507",924,52770964),
 ("typing_extensions","4.16.0","typing_extensions-4.16.0-py3-none-any.whl","481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",5,182767)]
HEAD="import numcodecs as NC\nfrom numcodecs import Zlib as Codec\n"
PROGRAM=HEAD+"""def enc(raw: bytes) -> bytes:
    return Codec(level=1).encode(raw)
def dec(wire: bytes) -> bytes:
    return NC.Zlib(level=1).decode(wire)
"""
HARNESS=r"""
#[test]
fn interoperability() {
  fn field<'a>(rest: &mut &'a [u8]) -> &'a [u8] {
    let n=u32::from_le_bytes(rest[..4].try_into().unwrap()) as usize;
    let (a,b)=rest[4..].split_at(n);*rest=b;a
  }
  use std::io::Write;
  let input=std::fs::read("fixtures.bin").unwrap();let mut rest=input.as_slice();
  let mut output=std::fs::File::create("encoded.bin").unwrap();
  let mut counts=[0usize;4];
  while let Some((&op,next))=rest.split_first(){
    rest=next;let a=field(&mut rest);let b=field(&mut rest);
    match op {
      0=>assert_eq!(DEC(py_bytes::Bytes::from_slice(a)).as_slice(),b),
      1=>assert!(py_numcodecs::decode_wire(a).is_err()),
      2=>{let wire=ENC(py_bytes::Bytes::from_slice(a));assert_eq!(wire.as_slice(),py_numcodecs::encode_wire(a).unwrap());assert_eq!(DEC(wire.clone()).as_slice(),a);
          output.write_all(&(wire.as_slice().len() as u32).to_le_bytes()).unwrap();output.write_all(wire.as_slice()).unwrap();},
      3=>assert!(py_numcodecs::encode_wire(a).is_err()),
      _=>panic!("op")
    }
    counts[op as usize]+=1;
  }
  assert_eq!(counts,COUNTS);
}
"""
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wheel-dir',required=True,type=P.Path);p.add_argument('--rustc',required=True,type=P.Path);a=p.parse_args()
 conv=P.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=a.rustc.resolve()
 assert sys.implementation.name=='cpython' and sys.version_info[:3]==(3,12,16)
 with tempfile.TemporaryDirectory(prefix='aor-numcodecs-') as tmp:
  d=P.Path(tmp);ref=d/'ref';ref.mkdir();seen=set()
  for name,version,file,sha,n,size in PINS:
   w=a.wheel_dir/file;assert H(w.read_bytes())==sha
   count=total=0
   with zipfile.ZipFile(w) as z:
    for m in z.infolist():
     q=P.PurePosixPath(m.filename);assert not q.is_absolute() and '..' not in q.parts and not stat.S_ISLNK(m.external_attr>>16)
     if m.is_dir():continue
     assert m.filename not in seen;seen.add(m.filename);b=z.read(m);assert len(b)==m.file_size
     dest=ref/q;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b);count+=1;total+=len(b)
   assert (count,total)==(n,size)
  assert len(seen)==976
  sys.path.insert(0,str(ref));sys.dont_write_bytecode=True
  import numcodecs,numpy
  assert str(ref) in numcodecs.__file__ and str(ref) in numpy.__file__ and numcodecs.__version__=='0.17.1'
  for name,version,*_ in PINS:assert importlib.metadata.version(name)==version
  C=numcodecs.Zlib(level=1)
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  def run(argv,**kw):return sp.run([str(x) for x in argv],cwd=d,capture_output=True,timeout=240,**kw)
  src=d/'input.py';out=d/'out.rs';exe=d/'program';native=d/'native.rs'
  rng=random.Random(269_0171)
  raws=[bytes([n%256])*n for n in range(257)]
  raws += [rng.randbytes(n) for n in [0,1,7,31,255,256,257,511,512,1024,32768,65534,65535,65536]]
  raws += [(b'abcde'*((n+4)//5))[:n] for n in [0,1,5,8192,32767,65535,65536]]
  raws += [rng.randbytes(rng.randrange(4097)) for _ in range(128)]
  records=bytearray();counts=[0]*4
  def record(op,blob,want=b''):
   records.extend(bytes([op])+struct.pack('<I',len(blob))+blob+struct.pack('<I',len(want))+want);counts[op]+=1
  for raw in raws:
   wire=C.encode(raw);assert type(wire) is bytes and C.decode(wire)==raw
   record(0,wire,raw);record(2,raw)
  for raw in [b'',b'abc',b'xy'*10000,bytes(range(256))*256]:
   for level in [0,1,6,9]:
    for strategy in [zlib.Z_DEFAULT_STRATEGY,zlib.Z_FIXED,zlib.Z_HUFFMAN_ONLY,zlib.Z_RLE]:
     comp=zlib.compressobj(level,zlib.DEFLATED,15,8,strategy);wire=comp.compress(raw)+comp.flush()
     assert C.decode(wire)==raw;record(0,wire,raw)
  good=C.encode(bytes(range(256))*20)
  strict_bad=[b'',b'bad',good[:1],good[:-1],good+good,good+b'x',good[:-1]+bytes([good[-1]^1]),b'\0'+good[1:],good[:2]+b'\x07'+good[-4:]]
  strict_bad.extend(good[:i] for i in range(2,len(good),7))
  for raw in strict_bad:record(1,raw)
  record(1,C.encode(b'x'*65537));record(1,b'x'*131073);record(3,b'x'*65537)
  d.joinpath('fixtures.bin').write_bytes(records)
  src.write_text(PROGRAM);r=run([sys.executable,'-I',conv,src,'-o',out]);assert r.returncode==0,r.stderr
  gen=out.read_text();enc=re.search(r'^fn (py_f_\d+_enc)\(',gen,re.M);dec=re.search(r'^fn (py_f_\d+_dec)\(',gen,re.M);assert enc and dec and 'mod py_numcodecs' in gen
  native.write_text(gen+HARNESS.replace('ENC',enc.group(1)).replace('DEC',dec.group(1)).replace('COUNTS',str(counts)))
  digests=[];valid=0
  for flags in [[],['-O']]:
   r=run([rustc,'--edition=2021','--test',*flags,native,'-o',exe]);assert r.returncode==0,r.stderr
   r=run([exe],env=env);assert r.returncode==0,r.stdout+r.stderr
   got=d.joinpath('encoded.bin').read_bytes();digests.append(H(got));off=0
   for raw in raws:
    n=struct.unpack_from('<I',got,off)[0];wire=got[off+4:off+4+n];off+=4+n
    assert len(wire)==n and wire[:2]==b'\x78\x01' and C.decode(wire)==raw and zlib.decompress(wire)==raw
    valid+=1
   assert off==len(got)
  assert digests[0]==digests[1]
  tests=[b'',b'hello',b"\x00'\xff",bytes(range(256)),*raws[::29]]
  source_digest=hashlib.sha256();bins=0
  for group in [tests[i:i+4] for i in range(0,len(tests),4)]:
   body=PROGRAM+'from base64 import b64encode\n'
   expected=[]
   for raw in group:
    wire=C.encode(raw);body+=f"raw={raw!r}\nwire=enc(raw)\nprint(b64encode(wire))\nprint(dec(wire)==raw)\nprint(dec({wire!r})==raw)\n";expected.append(raw)
   src.write_text(body);r=run([sys.executable,'-I',conv,src,'-o',out]);assert r.returncode==0,r.stderr
   # Known synthetic source only. Exact decoded lines come from actual pinned API.
   oracle=run([sys.executable,'-S','-c',f'import sys;sys.path.insert(0,{str(ref)!r});exec(compile(open({str(src)!r}).read(),{str(src)!r},"exec"))']);assert oracle.returncode==0 and not oracle.stderr,oracle.stderr
   q=oracle.stdout.splitlines();assert len(q)==3*len(group)
   for flags in [[],['-O']]:
    r=run([rustc,'--edition=2021',*flags,out,'-o',exe]);assert r.returncode==0,r.stderr
    got=run([exe],env=env);assert got.returncode==0 and not got.stderr,got.stderr
    lines=got.stdout.splitlines();assert len(lines)==len(q);bins+=1
    for i,raw in enumerate(expected):
     assert lines[3*i+1:3*i+3]==q[3*i+1:3*i+3]==[b'True',b'True']
     for encoded in [lines[3*i],q[3*i]]:
      assert C.decode(base64.b64decode(ast.literal_eval(encoded.decode())))==raw
    source_digest.update(got.stdout)
  rejects=["print(Codec(level=1).decode(b'x',out=None))","x=Codec(level=1)","print(Codec(level=True).encode(b'x'))","print(Codec(1).encode(b'x'))","print(Codec(level=1).encode(open('MUST_NOT_EXIST','w')))","print(Codec(level=1).encode(1))","print(Codec(level=1).get_config())","from numcodecs import BZ2","from numcodecs import Zlib as print"]
  atomic=0
  for stmt in rejects:
   src.write_text(HEAD+stmt+'\n')
   for mode in ('stdout','fresh','existing'):
    if out.exists():out.unlink()
    if mode=='existing':out.write_bytes(b'prior')
    r=run([sys.executable,'-I',conv,src,*([] if mode=='stdout' else ['-o',out])])
    assert r.returncode!=0 and not r.stdout.strip() and b'input.py:3:' in r.stderr and not d.joinpath('MUST_NOT_EXIST').exists(),r.stderr
    assert (out.read_bytes()==b'prior') if mode=='existing' else not out.exists()
    atomic+=1
  src.write_text('print(1)\n');plain=run([sys.executable,'-I',conv,src]);src.write_text(HEAD+'print(1)\n');unused=run([sys.executable,'-I',conv,src]);assert plain.returncode==unused.returncode==0 and plain.stdout==unused.stdout
  print(json.dumps({'pinned_members':len(seen),'direct_counts':counts,'direct_valid_pinned_reopens':valid,'native_wire_digest':digests[0],'source_groups':len(tests),'source_bins':bins,'source_digest':source_digest.hexdigest(),'atomic_reject_modes':atomic,'unused':1}))
if __name__=='__main__':main()
