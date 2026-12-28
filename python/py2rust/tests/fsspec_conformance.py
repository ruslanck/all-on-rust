"""fsspec 2026.9.0 memory filesystem: pinned wheel, native debug/release and atomic rejections."""
import argparse,hashlib,pathlib as P,zipfile,stat,tempfile,sys,subprocess,random,os
SHA='8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f'
FILENAME='fsspec-2026.9.0-py3-none-any.whl'
HEAD="from fsspec import filesystem as F\nimport fsspec as FS\n"
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wheel-dir',required=True,type=P.Path);p.add_argument('--rustc',required=True,type=P.Path);a=p.parse_args()
 conv=P.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=a.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-fsspec-') as tmp:
  d=P.Path(tmp);ref=d/'reference';w=a.wheel_dir.resolve()/FILENAME
  assert hashlib.sha256(w.read_bytes()).hexdigest()==SHA and w.stat().st_size==221738
  seen=set()
  with zipfile.ZipFile(w) as z:
   for item in z.infolist():
    v=P.PurePosixPath(item.filename);assert not v.is_absolute() and '..' not in v.parts and not stat.S_ISLNK(item.external_attr>>16)
    if item.is_dir():continue
    assert item.filename not in seen;seen.add(item.filename);dest=ref/v;dest.parent.mkdir(parents=True,exist_ok=True);data=z.read(item);assert len(data)==item.file_size;dest.write_bytes(data)
  assert len(seen)==62
  sys.path.insert(0,str(ref));sys.dont_write_bytecode=True
  import fsspec
  from fsspec.implementations.memory import MemoryFileSystem
  assert fsspec.__version__=='2026.9.0' and str(ref) in fsspec.__file__
  env={'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
  def run(argv,**kwargs):return subprocess.run([str(x) for x in argv],cwd=d,capture_output=True,timeout=120,**kwargs)
  source=d/'test.py';rust=d/'test.rs';binary=d/('test.exe' if os.name=='nt' else 'test');rng=random.Random(270)
  h=hashlib.sha256();nseq=0;native=0;guards=0
  for batch in range(8):
   MemoryFileSystem.store.clear();a=fsspec.filesystem('memory');b=fsspec.filesystem('memory')
   lines=["a=F('memory')","b=FS.filesystem('memory')"];want=[]
   for i in range(16):
    leaf='x'+''.join(rng.choice('aBc01_.-') for _ in range((batch*16+i)%126))+str(i)
    pth=[leaf,'/'+leaf,'memory:///'+leaf+'//']
    lens=[0,1,7,256,4096];n=lens[(batch+i)%len(lens)];data=bytes(rng.randrange(256) for _ in range(n));new=data[::-1]
    a.pipe(pth[1],data);v=b.cat(pth[2]);assert v==data
    lines += [f"a.pipe({pth[1]!r},{data!r})",f"print(b.cat({pth[2]!r}))",f"print(len(a.cat({pth[0]!r})))"]
    want.extend([repr(v),str(len(v))]);b.pipe(pth[0],new);assert a.cat(pth[1])==new and v==data
    lines += [f"b.pipe({pth[0]!r},{new!r})",f"print(a.cat({pth[1]!r}))"];want.append(repr(new));nseq+=1
   source.write_text(HEAD+'\n'.join(lines)+'\n');res=run([sys.executable,'-I',conv,source,'-o',rust]);assert res.returncode==0,(res.stdout,res.stderr)
   want=('\n'.join(want)+'\n').encode();h.update(want)
   for opt in ([],['-O']):
    r=run([rustc,'--edition=2021','-Awarnings',*opt,rust,'-o',binary]);assert r.returncode==0,r.stderr
    r=run([binary],env=env);assert r.returncode==0 and not r.stderr and r.stdout==want,(r.returncode,r.stdout[:256],r.stderr);native+=1
  for path in ('missing','memory:///Other//','///another///'):
   MemoryFileSystem.store.clear()
   try:fsspec.filesystem('memory').cat(path);raise AssertionError
   except FileNotFoundError as e:want=('FileNotFoundError: '+str(e)).encode()
   source.write_text(HEAD+"f=F('memory')\n"+f"print(f.cat({path!r}))\n");assert run([sys.executable,'-I',conv,source,'-o',rust]).returncode==0
   for opt in ([],['-O']):
    assert run([rustc,'--edition=2021','-Awarnings',*opt,rust,'-o',binary]).returncode==0
    q=run([binary],env=env);assert q.returncode!=0 and not q.stdout and want in q.stderr and b'test.py:4:' in q.stderr,q;native+=1
  rejects=["f=F('file')\nf.pipe('x',b'a')\n","f=F('memory',global_store=False)\nf.pipe('x',b'a')\n","f=F('memory')\nf.pipe('x/y',b'a')\n",
           "f=F('memory')\nf.pipe('file://x',b'a')\n","f=F('memory')\nf.pipe('x',b'a',mode='create')\n","f=F('memory')\nf.pipe('x',open('MUST_NOT_EXIST','w'))\n",
           "f=F('memory')\nprint(f.cat('x',recursive=True))\n","f=F('memory')\nprint(f.cat('*'))\n","f=F('memory')\nprint(f.cat(['x']))\n","f=F('memory')\nprint(f.cat('..'))\n",
           "f=F('memory')\nprint(f.cat('/'))\n","f=F('memory')\nprint(f.cat('ф'))\n","f=F('memory')\nprint(f.cat('"+'x'*129+"'))\n",
           "f=F('memory')\nf.pipe('x',"+repr(b'x'*4097)+")\n","f=F('memory')\nf.pipe('x',b'a')\nimport fsspec as Late\n",
           "f=F('memory')\nx=f\n","f=F('memory')\nf.open('x','wb')\n","f=F('memory')\nprint(other.cat('x'))\n",
           "f=F('memory')\n"+''.join(f"f.pipe('x{i}',b'a')\n" for i in range(17)),
           "f=F('memory')\n"*17+"print(f.cat('x'))\n","f=F('memory')\n"+"print(f.cat('x'))\n"*257]
  for bad in rejects:
   source.write_text(HEAD+bad);rust.unlink(missing_ok=True)
   for args,prior in [([],None),(['-o',rust],None),(['-o',rust],b'old file')]:
    if prior:rust.write_bytes(prior)
    q=run([sys.executable,'-I',conv,source,*args]);assert q.returncode!=0 and not q.stdout and b'test.py:' in q.stderr,q
    assert (not rust.exists() if prior is None else rust.read_bytes()==prior) and not (d/'MUST_NOT_EXIST').exists();guards+=1
  print('PASS fsspec',nseq,'write/overwrite/read groups',native,'native debug/release binaries',guards,'atomic rejects',h.hexdigest())
if __name__=='__main__':main()
