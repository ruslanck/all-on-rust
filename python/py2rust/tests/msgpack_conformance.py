"""Pinned msgpack 1.2.4 scalar codec vs actual compiled Rust."""
from __future__ import annotations
import argparse,hashlib,os,random,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
PIN="c4d5bbdbea8f5669b3a734d6c226772804fb120848f99cbe63a0ddee63b049c9"
ROOT=Path(__file__).resolve().parents[1]
HEADER="import msgpack as m\nfrom msgpack import packb as p, unpackb as u\n"
# Boundary and random coverage. Native source validates literal bytes; test
# fixtures are produced by actual pinned C extension, not embedded Python runtime.
def values():
    ints={0,-1,-32,-33,-128,-129,127,128,255,256,65535,65536}
    for n in (-(1<<63),-(1<<31),-(1<<15),-128,-32,0,127,255,65535,(1<<32)-1,(1<<64)-1):
        for j in range(-2,3):
            if -(1<<63)<=n+j<(1<<64):ints.add(n+j)
    rng=random.Random(155)
    for n in sorted(ints):yield n
    for _ in range(500):yield rng.randrange(-(1<<63),1<<64)
    alphabet='aЯ雪🦆\x00\x7f\U0010ffff'
    for n in (0,1,2,30,31,32,33,254,255,256,257,4095,4096):
        yield 'x'*n
        yield bytes((j*193)%256 for j in range(n))
    for n in (7,8,15,16,31,32,63,64,127,128,1023,1024):
        yield '🦆'*n
    for _ in range(220):
        yield ''.join(rng.choices(alphabet,k=rng.randrange(0,100)))
        yield rng.randbytes(rng.randrange(0,100))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--rustc',default='rustc')
    parser.add_argument('--converter',type=Path,default=ROOT/'py2rust.py')
    args=parser.parse_args();wheel=args.reference.resolve()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN and sys.version_info[:3]==(3,12,16)
    rustc=shutil.which(args.rustc);assert rustc
    refenv={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')}
    refenv.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")
    def run(argv,cwd,e=refenv):
        return subprocess.run([str(x) for x in argv],cwd=cwd,env=e,stdin=subprocess.DEVNULL,capture_output=True,timeout=140)
    def require(r):assert r.returncode==0,(r.args,r.stdout[-800:],r.stderr[-2000:])
    total=runs=rejects=count=0
    with tempfile.TemporaryDirectory(prefix='aor-msgpack-') as tmp:
        folder=Path(tmp);src=folder/'input.py';rust=folder/'program.rs';exe=folder/'native'
        ref=folder/'ref';ref.mkdir()
        with zipfile.ZipFile(wheel) as z:
            assert all(not n.startswith('/') and '..' not in Path(n).parts for n in z.namelist())
            z.extractall(ref)
        oracleenv=refenv|{'PYTHONPATH':str(ref)}
        probe=run([sys.executable,'-S','-c',"import msgpack,sys; print(msgpack.__version__); assert sys.argv[1] in msgpack.__file__ and msgpack.Packer.__module__=='msgpack._cmsgpack'",ref],folder,oracleenv);require(probe);assert probe.stdout==b'1.2.4\n'
        src.write_text("import msgpack\n"+''.join(f"print(msgpack.packb({v!r},use_bin_type={flag!r}).hex())\n" for v in values() for flag in (True,False)))
        refdata=run([sys.executable,'-S',src],folder,oracleenv);require(refdata)
        wires=[bytes.fromhex(line.decode()) for line in refdata.stdout.splitlines()]
        pairs=[(v,flag) for v in values() for flag in (True,False)]
        assert len(wires)==len(pairs)
        statements=[]
        for (v,flag),wire in zip(pairs,wires):
            statements.append(f"print(p({v!r},use_bin_type={flag!r}) == {wire!r})")
            statements.append(f"print(u({wire!r},raw=True))")
            # old raw bytes may be invalid UTF-8; bin and all str/int valid
            if type(v) is not bytes or flag:
                statements.append(f"print(u({wire!r},raw=False))")
            else:
                try:v.decode('utf-8')
                except UnicodeError:pass
                else:statements.append(f"print(u({wire!r},raw=False))")
        # Non-minimal width and full 32-bit raw/bin headers, both raw modes.
        extra=[b'\xcc\x01',b'\xcd\x00\x01',b'\xce\0\0\0\x01',b'\xcf'+bytes(7)+b'\x01',b'\xd0\x01',b'\xd1\xff\xff',b'\xd2'+bytes(4),b'\xd3'+bytes(8),
               b'\xd9\x01a',b'\xda\0\x01a',b'\xdb\0\0\0\x01a',b'\xc4\1a',b'\xc5\0\1a',b'\xc6\0\0\0\1a',b'\xdb\0\0\x10\0'+b'x'*4096,b'\xc6\0\0\x10\0'+bytes(4096)]
        for doc in extra:
            for flag in (True,False):statements.append(f"print(u({doc!r},raw={flag!r}))")
        count=len(statements)
        for i in range(0,count,96):
            src.write_text(HEADER+'\n'.join(statements[i:i+96])+'\n')
            want=run([sys.executable,'-S',src],folder,oracleenv);require(want)
            tr=run([sys.executable,args.converter.resolve(),src,'-o',rust],folder);require(tr)
            assert b'mod py_msgpack' in rust.read_bytes() and b'mod py_bytes' in rust.read_bytes()
            src.unlink()
            for flags in ([],['-O']):
                built=run([rustc,'--edition=2021',*flags,rust,'-o',exe],folder);require(built)
                got=run([exe],folder,refenv|{'PATH':''});require(got)
                assert got.stdout==want.stdout and not got.stderr,(i,flags,got.stdout[-800:],want.stdout[-800:],got.stderr)
                runs+=1;total+=len(got.stdout)
        outside = [b'',b'\xc0',b'\xc1',b'\xc2',b'\xc3',b'\xca'+bytes(4),b'\x90',b'\x80',b'\xc7\0\0',b'\xa1',b'\xa0x',b'\xa1\xff',b'\xa3\xed\xa0\x80',b'\xc4',b'\xc4\x02x',b'\xc5\x10\x01'+b'x'*4097,b'\xdb\xff\xff\xff\xff',b'\xcc',b'\xcf'+bytes(7),b'\xd3'+bytes(9),b'\x01\x02']
        operations=[f"u({x!r})" for x in outside]+[
            "u()","u(b'1',False)","u(p(1))","u('x')","u(b'1',raw=0)","u(b'1',raw=not True)","u(b'1',use_list=True)","u(b'1',object_hook=print)","u(*[b'1'])","x=b'1'\nu(x)",
            "p()","p(1,False)","p(True)","p(None)","p(1.0)","p([])","p({'x':1})","p(1,use_bin_type=0)","p(1,raw=True)","p(1,use_bin_type=not False)","p("+repr('x'*4097)+")",
            "m.Unpacker()","m.pack(1,'MUST_NOT_EXIST')","from msgpack import *","from msgpack import load","import msgpack as str","from msgpack import packb as __builtins__","m=1","p=2","u(open('MUST_NOT_EXIST','w'))",
        ]
        for stmt in operations:
            src.write_text(HEADER+stmt+'\n')
            for arg in ([],['-o',rust]):
                rust.write_bytes(b'UNCHANGED')
                rejected=run([sys.executable,args.converter.resolve(),src,*arg],folder)
                assert rejected.returncode!=0 and not rejected.stdout and rust.read_bytes()==b'UNCHANGED',(stmt, arg, rejected.stdout, rejected.stderr)
                assert not (folder/'MUST_NOT_EXIST').exists()
                rejects+=1
        src.write_text('print(1)\n');a=run([sys.executable,args.converter.resolve(),src],folder);require(a)
        for header in ('import msgpack\n','import msgpack as T\n','from msgpack import unpackb\n','from msgpack import packb as P\n'):
            src.write_text(header+'print(1)\n');b=run([sys.executable,args.converter.resolve(),src],folder);require(b);assert a.stdout==b.stdout
    print(f'PASS msgpack: {len(pairs)} reference pack inputs, {count} statements, {runs} actual binaries, {total} exact stdout bytes, {rejects} atomic rejects, 4 inert imports')
if __name__=='__main__':main()
