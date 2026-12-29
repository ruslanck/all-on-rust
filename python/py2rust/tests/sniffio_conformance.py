"""Pinned sniffio synthetic local asyncio conformance."""
import hashlib,sys,subprocess,tempfile,zipfile,stat,os
from pathlib import Path as P
PIN="2f6da418d1f1e0fddd844478f41680e794e6051915791a034ff65e5f100525a2"
SAMPLE='import asyncio as A\nfrom sniffio import current_async_library as lookup\nasync def probe()->str:\n    await A.sleep(0)\n    return lookup()\nprint(A.run(probe()))\nprint(A.run(probe()))\n'
BAD=[
'import sniffio\nprint(sniffio.current_async_library(1))\n',
'import sniffio\nprint(sniffio.current_async_library(x=1))\n',
'import sniffio\nx=sniffio.current_async_library()\n',
'import sniffio\nprint(sniffio.current_async_library(),1)\n',
'import sniffio\nprint(sniffio.current_async_library(),end="")\n',
'import sniffio\nprint(sniffio.current_async_library())\nprint(1)\n',
'import sniffio\nprint(sniffio.current_async_library())\nopen("MUST_NOT_EXIST","w")\n',
'import sniffio\nfrom sniffio import AsyncLibraryNotFoundError\nprint(sniffio.current_async_library())\n',
'import sniffio as print\nprint.current_async_library()\n',
'import sniffio\nprint(sniffio.current_async_library())\n'*17,
SAMPLE.replace('A.sleep(0)','A.sleep(1)'),
SAMPLE.replace('A.sleep(0)','A.sleep(False)'),
SAMPLE.replace('A.sleep(0)','A.sleep(delay=0)'),
SAMPLE.replace('A.sleep(0)','A.sleep(0.0)'),
SAMPLE.replace('    await A.sleep(0)\n','    await A.sleep(0)\n'*17),
SAMPLE.replace('probe()->str','probe(x:int)->str'),
SAMPLE.replace('probe()->str','probe()->int'),
SAMPLE.replace('    return lookup()','    return lookup(1)'),
SAMPLE.replace('    return lookup()','    return lookup()+ "?"'),
SAMPLE.replace('    return lookup()','    print(lookup())\n    return lookup()'),
SAMPLE.replace('A.run(probe())','A.run(probe)'),
SAMPLE.replace('A.run(probe())','A.run(probe(1))'),
SAMPLE.replace('A.run(probe())','A.run(probe(),debug=True)'),
SAMPLE.replace('A.run(probe())','probe()'),
SAMPLE+'print=1\n',
SAMPLE+'str=1\n',
SAMPLE+'__builtins__=1\n',
SAMPLE.replace('async def probe','def probe'),
SAMPLE.replace('print(A.run(probe()))\n',''),
SAMPLE.replace('import asyncio as A\n','import asyncio as A\nimport math\n'),
SAMPLE.replace('    await A.sleep(0)','    open("MUST_NOT_EXIST","w")'),
SAMPLE.replace('print(A.run(probe()))\n','print(A.run(probe()))\n'*17),
SAMPLE.replace('    return lookup()','    return lookup()\nasync def other()->str:\n    return lookup()'),
]
def run(a,cwd,env=None):return subprocess.run([str(x) for x in a],cwd=cwd,env=env,capture_output=True,timeout=90)
def main():
 wheel=P(sys.argv[1]).resolve(); rustc=P(sys.argv[2]).resolve(); root=P(__file__).resolve().parents[1]
 assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PIN and sys.version_info[:3]==(3,12,16)
 with tempfile.TemporaryDirectory() as td:
  p=P(td);ref=p/'ref';ref.mkdir()
  with zipfile.ZipFile(wheel) as z:
   assert len(z.infolist())==13
   for info in z.infolist():
    q=P(info.filename);assert not q.is_absolute() and '..' not in q.parts and not stat.S_ISLNK(info.external_attr>>16)
    t=ref/q;t.parent.mkdir(parents=True,exist_ok=True);data=z.read(info);t.write_bytes(data);assert t.read_bytes()==data
  src=p/'fixture.py'; rs=p/'test.rs'; binary=p/'test'; oracle=p/'oracle.py'
  oracle.write_text("import sys,runpy,importlib.metadata as m\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\nimport sniffio\nassert m.version('sniffio')=='1.3.1' and Path(sniffio.__file__).is_relative_to(Path(sys.argv[1]))\ntry:runpy.run_path(sys.argv[2],run_name='__main__')\nexcept sniffio.AsyncLibraryNotFoundError as e:print(type(e).__name__+': '+str(e),file=sys.stderr);sys.exit(1)\n")
  fixtures=[]
  for n in range(17):
   h='import asyncio as A\nfrom sniffio import current_async_library as lookup\nasync def probe()->str:\n'+'    await A.sleep(0)\n'*n+'    return lookup()\n'
   fixtures.append(h+'print(A.run(probe()))\n'*(n%16+1))
  fixtures += [SAMPLE+'print(lookup())\n','from sniffio import current_async_library as lookup\nprint(lookup())\n','import sniffio\nsniffio.current_async_library()\n', SAMPLE.replace('from sniffio import current_async_library as lookup','import sniffio as S').replace('lookup()','S.current_async_library()')]
  payload=b''
  for fixture in fixtures:
   src.write_text(fixture);exp=run([sys.executable,'-I',oracle,ref,src],p)
   assert exp.returncode in (0,1)
   cv=run([sys.executable,'-I',root/'py2rust.py',src,'-o',rs],p);assert cv.returncode==0,(fixture,cv.stderr)
   assert b'py_sniffio::current(' in rs.read_bytes()
   src.unlink()
   for flags in ([],['-O']):
    co=run([rustc,'--edition=2021','-Awarnings',*flags,rs,'-o',binary],p);assert co.returncode==0,co.stderr
    got=run([binary],p,{'PATH':'','LANG':'C.UTF-8','LC_ALL':'C.UTF-8'})
    assert got.returncode==exp.returncode and got.stdout==exp.stdout,(fixture,got,exp)
    if exp.returncode:assert got.stderr.rstrip().endswith(exp.stderr.rstrip()),got.stderr
    else:assert not got.stderr
   payload+=exp.stdout+exp.stderr
  for fixture in BAD:
   src.write_text(fixture)
   for mode in ('stdout','new','old'):
    rs.unlink(missing_ok=True)
    if mode=='old':rs.write_bytes(b'// keep\n')
    got=run([sys.executable,'-I',root/'py2rust.py',src]+([] if mode=='stdout' else ['-o',rs]),p)
    assert got.returncode and not got.stdout and b'fixture.py:' in got.stderr,(fixture,got)
    assert (rs.read_bytes()==b'// keep\n') if mode=='old' else not rs.exists()
    assert not (p/'MUST_NOT_EXIST').exists()
  print(len(fixtures),'source workflows',len(fixtures)*2,'actual debug/opt binaries',len(payload),'reference bytes',hashlib.sha256(payload).hexdigest(),len(BAD)*3,'atomic rejects;13 pin members')
if __name__=='__main__':main()
