#!/usr/bin/env python3
"""Pinned native ordinary DNS presentation-string conformance (no DNS requests)."""
import argparse,hashlib,io,pathlib as P,random,stat,subprocess as sp,sys,tempfile,zipfile
PIN='af15f7d385a6ae2fb35a796fde2138004c8c42c7389090e2addc83e3b3340fd8'
FORMS=[('import dns.name\n','dns.name.from_text'),('import dns.name as D\n','D.from_text'),('from dns import name as N\n','N.from_text'),('from dns.name import from_text as F\n','F')]
BAD=[
 'print(dns.name.from_text("example.").to_text(True))','print(dns.name.from_text("example.").to_text(omit_final_dot=False))',
 'print(dns.name.from_text("example.",origin=None).to_text())','print(dns.name.from_text("example.",idna_codec=None).to_text())',
 'print(dns.name.from_text(text="example.").to_text())','print(dns.name.from_text(*["example."]).to_text())',
 'print(dns.name.from_text(b"example.").to_text())','print(dns.name.from_text("例子.example.").to_text())',
 'print(dns.name.from_text("example\\n.").to_text())','print(dns.name.from_text("example").to_text())',
 'print(dns.name.from_text("@").to_text())','print(dns.name.from_text("").to_text())',r'print(dns.name.from_text(r"a\.").to_text())',
 'print(dns.name.from_text("example.").to_wire())','print(dns.name.from_text("example.").to_unicode())',
 'x=dns.name.from_text("example.")','x="example."\nprint(dns.name.from_text(x).to_text())',
 'print(dns.name.from_text(open("MUST_NOT_EXIST","w")).to_text())','print(dns.name.from_text(1).to_text())',
 'print(dns.name.from_text("example.").labels)','print(dns.name.from_text("example.").canonicalize())',
 'def f()->str:\n    return dns.name.from_text("example.").to_text()\nprint(f())',
 'from dns.name import Name','from dns.name import *','from dns.name import from_text as printk\nprintk=1',
 'from dns.name import from_text as print','from dns import resolver','import dns.resolver','import dns.name as __builtins__',
 'print=1\nx=dns.name.from_text("example.").to_text()','__builtins__=1\nprint(dns.name.from_text("example.").to_text())',
 'print(dns.name.from_text('+repr('a'*1025+'.')+').to_text())',
]
SYNTACTIC=['a..','..',r'\999.',r'\01.',r'\12x.','a'*64+'.','a.'*128,'.'.join(['a'*63]*4)+'.']
E={'PATH':'','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','TZ':'UTC'}
def run(cmd,cwd,env=None):return sp.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=180)
def ok(p): assert p.returncode==0 and not p.stderr,(p.returncode,p.stdout[-1000:],p.stderr[-2000:]);return p.stdout

def main():
 p=argparse.ArgumentParser();p.add_argument('--wheel-dir',required=True,type=P.Path);p.add_argument('--rustc',required=True,type=P.Path);a=p.parse_args();conv=P.Path(__file__).resolve().parents[1]/'py2rust.py';rustc=a.rustc.resolve()
 with tempfile.TemporaryDirectory(prefix='aor-dns-') as td:
  d=P.Path(td);ref=d/'reference';wheel=a.wheel_dir.resolve()/'dnspython-2.9.2-py3-none-any.whl';blob=wheel.read_bytes();assert hashlib.sha256(blob).hexdigest()==PIN
  with zipfile.ZipFile(io.BytesIO(blob)) as z:
   count=0
   for f in z.infolist():
    p=P.PurePosixPath(f.filename);assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(f.external_attr>>16)
    if f.is_dir():continue
    dest=ref/p;assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(f));count+=1
   assert count==166
  init=f"import pathlib,sys;sys.path.insert(0,{str(ref)!r});import dns,dns.name;assert dns.__version__=='2.9.2' and pathlib.Path(dns.name.__file__).is_relative_to({str(ref)!r});\n"
  rng=random.Random(310291);names=['.','Mixed.Example.',r'a\046b.\065.',r'\000.\255.',r'\..',r'\\.','@.', 'x y.', 'a'*63+'.','.'.join(['a'*63]*3+['a'*61])+'.','a.'*127]
  names += [f'\\{i:03d}.' for i in range(256)]
  # Independent deterministic reference valid mixed decimal/backslash/plain spellings.
  for i in range(220):
   remain=rng.randint(2,254);labels=[]
   while remain>=2:
    n=rng.randint(1,min(63,remain-1));label=[]
    for _ in range(n):
     b=rng.randrange(256);forms=[f'\\{b:03d}']
     if 32<=b<=126:
      if b not in (46,92):forms.append(chr(b))
      if not 48<=b<=57:forms.append('\\'+chr(b))
     label.append(rng.choice(forms))
    labels.append(''.join(label));remain-=n+1
    if rng.randrange(3)==0:break
   names.append('.'.join(labels)+'.')
  h=hashlib.sha256();lines=0;binaries=0
  for i in range(0,len(names),64):
   block=names[i:i+64];im,call=FORMS[(i//64)%len(FORMS)]
   s=im+''.join(f'print({call}({v!r}).to_text())\n' for v in block)
   folder=d/f'p{i}';folder.mkdir();f=folder/'test.py';r=folder/'test.rs';e=folder/'test';f.write_text(s)
   refout=ok(run([sys.executable,'-I','-c',init+s],folder,E));assert len(refout.splitlines())==len(block)
   ok(run([sys.executable,'-I',conv,f,'-o',r],folder));assert b'mod py_dns {' in r.read_bytes();f.unlink()
   for opts in ([],['-O']):
    ok(run([rustc,'--edition=2021','-Awarnings',*opts,r,'-o',e],folder));actual=ok(run([e],folder,E));assert refout==actual,(i,opts);h.update(actual);lines+=len(block);binaries+=1;e.unlink()
  for i,s in enumerate(BAD):
   folder=d/f'n{i}';folder.mkdir();f=folder/'test.py';r=folder/'test.rs';f.write_text('import dns.name\n'+s+'\n')
   for cmd in ([f,'-o',r],[f]):
    got=run([sys.executable,'-I',conv,*cmd],folder);assert got.returncode and not got.stdout and not r.exists() and not (folder/'MUST_NOT_EXIST').exists(),(s,got.stdout,got.stderr)
   r.write_bytes(b'preserve');got=run([sys.executable,'-I',conv,f,'-o',r],folder);assert got.returncode and not got.stdout and r.read_bytes()==b'preserve' and not (folder/'MUST_NOT_EXIST').exists(),(s,got.stdout,got.stderr)
  for i,s in enumerate(SYNTACTIC):
   folder=d/f'e{i}';folder.mkdir();f=folder/'test.py';r=folder/'test.rs';e=folder/'test';text='import dns.name\n'+f'print(dns.name.from_text({s!r}).to_text())\n';f.write_text(text)
   py=run([sys.executable,'-I','-c',init+text],folder,E);assert py.returncode and not py.stdout
   # Python's final traceback line is exactly dns.name.Class: message.
   expected=py.stderr.rstrip().splitlines()[-1];assert expected.startswith(b'dns.name.')
   ok(run([sys.executable,'-I',conv,f,'-o',r],folder));ok(run([rustc,'--edition=2021','-Awarnings',r,'-o',e],folder));got=run([e],folder,E);assert got.returncode==1 and not got.stdout and got.stderr.rstrip().endswith(b': runtime error: '+expected),(s,got.stderr,expected);binaries+=1
  print(f'PASS {len(names)} valid names, {binaries} actual Rust binaries, {lines} exact lines, {3*len(BAD)} atomic rejects, {len(SYNTACTIC)} runtime errors, {count} pinned wheel members; stdout sha256 {h.hexdigest()}')
if __name__=='__main__':main()
