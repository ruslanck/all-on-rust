"""Pinned structlog 26.1.0 reference-only comparison with actual Rust executables."""
import argparse
import hashlib
import os
import pathlib
import random
import shutil
import subprocess as sub
import sys
import tempfile

WHEEL_SHA = 'e081a26d6c373e6d201eca24eede26d8ffab07f88f477822e679183428d3d91e'
PREFIX = '''from structlog import ReturnLogger as R
import structlog as S
'''


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=pathlib.Path,required=True)
    p.add_argument('--converter',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'py2rust.py')
    p.add_argument('--rustc',default='rustc')
    opt=p.parse_args()
    assert sys.version_info[:3]==(3,12,16) and sys.platform=='linux'
    wheel=opt.reference.resolve()
    assert wheel.name=='structlog-26.1.0-py3-none-any.whl' and hashlib.sha256(wheel.read_bytes()).hexdigest()==WHEEL_SHA
    rustc=pathlib.Path(shutil.which(opt.rustc)).resolve();conv=opt.converter.resolve()
    native={'PATH':'','LC_ALL':'C.UTF-8','TERM':'dumb'};refenv={**native,'PYTHONPATH':str(wheel),'PYTHONUTF8':'1'}
    def run(argv,cwd,env):return sub.run(list(map(str,argv)),cwd=cwd,env=env,stdin=sub.DEVNULL,capture_output=True,timeout=60)
    base=PREFIX+'''def seen(text: str) -> str:
    print("seen")
    return text
v=R().info(seen("Привет😀\\x00\\x1b[31m{a}"))
a=v
print(a, len(a), a==v, bool(a))
print(S.ReturnLogger().info(""))
print(False and bool(R().info(OVER)))
print(True or bool(R().info(OVER)))
'''.replace('OVER',repr('a'*65537))
    values=['','\x00','\n\r\t\x07\x08\x0b\x0c\x7f','\x1b[31mred\x1b[0m','<red>x</red>','{x} {{}} {}','Привет 😀','e\u0301','\u0080','\U0010ffff','a'*65536,'Ж'*32768,'😀'*16384]
    for i,v in enumerate(values):
        target='R()' if i%2 else 'S.ReturnLogger()'
        base+=f'print({target}.info({v!r}))\n'
    rng=random.Random(125);alphabet=['a','\x00','\r','\n','\t','\x1b[0m','😀','Ж','\u0301','{}','{a}','\u007f','\u0080','\U0010ffff']
    sources=[base]
    for n in range(4):
        source=PREFIX
        for i in range(100):
            v=''.join(rng.choice(alphabet) for _ in range(rng.randrange(80)));target='R()' if i%2 else 'S.ReturnLogger()'
            source+=f'print({target}.info({v!r}))\n'
        sources.append(source)
    runs=stdout=atomic=runtime=unused=0
    with tempfile.TemporaryDirectory(prefix='aor-structlog-') as tmp:
        d=pathlib.Path(tmp);path=d/'test.py';rs=d/'test.rs'
        for source in sources:
            path.write_text(source);r=run([sys.executable,conv,path,'-o',rs],d,native);assert r.returncode==0,r.stderr
            ref=run([sys.executable,'-S',path],d,refenv);assert ref.returncode==0 and not ref.stderr,ref.stderr
            for mode,flags in [('debug',[]),('optimized',['-O'])]:
                exe=d/mode;c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
                got=run([exe],d,native);assert (got.returncode,got.stdout,got.stderr)==(ref.returncode,ref.stdout,ref.stderr),(mode,got.stderr,ref.stderr);runs+=1;stdout+=len(got.stdout)
        bad=[
            'saved=R()', 'print(R)', 'R()', 'R(1).info("x")', 'R(x="y").info("x")',
            'R(*()).info("x")', 'R(**{}).info("x")', 'R().info()', 'R().info(1)', 'R().info(True)',
            'R().info(b"x")', 'R().info(None)', 'R().info([1])', 'R().info({})', 'R().info(1.0)',
            'R().info("x","y")', 'R().info("x",key="y")', 'R().info(msg="x")', 'R().info(*("x",))',
            'R().info("x",**{})', 'R().warning("x")', 'R().msg("x")', 'R().log("x")',
            'saved=R().info', 'R().info="x"', 'from structlog import *','from structlog import get_logger',
            'from structlog import ReturnLogger as print','import structlog.testing','from structlog.testing import ReturnLogger',
            'import structlog as __annotations__', 'R=2', 'def f(R: str)->str:\n    return R',
            'R().info(open("MUST_NOT_EXIST","w"))',
        ]
        for text in bad:
            path.write_text(PREFIX+text+'\n');rs.write_bytes(b'old')
            for flags in ([],['-o',rs]):
                result=run([sys.executable,conv,path,*flags],d,native)
                assert result.returncode!=0 and result.stdout==b'' and b'error:' in result.stderr and rs.read_bytes()==b'old' and not (d/'MUST_NOT_EXIST').exists(),(text,result.stderr);atomic+=1
        for value in ('a'*65537,'Ж'*32769,'😀'*16385):
            path.write_text(PREFIX+f'print(R().info({value!r}))\n');t=run([sys.executable,conv,path,'-o',rs],d,native);assert t.returncode==0,t.stderr
            for mode,flags in [('debug',[]),('optimized',['-O'])]:
                exe=d/mode;c=run([rustc,'--edition=2021',*flags,rs,'-o',exe],d,{**native,'PATH':os.environ.get('PATH','')});assert c.returncode==0,c.stderr
                got=run([exe],d,native);assert got.returncode!=0 and not got.stdout and b'ValueError: outside supported structlog 65536-byte message subset' in got.stderr,got.stderr;runtime+=1
        path.write_text('print(1)\n');plain=run([sys.executable,conv,path],d,native)
        for imports in ('import structlog\n','from structlog import ReturnLogger as R\n',PREFIX):
            path.write_text(imports+'print(1)\n');got=run([sys.executable,conv,path],d,native)
            assert plain.returncode==got.returncode==0 and plain.stdout==got.stdout and b'mod py_structlog' not in got.stdout;unused+=1
    print(dict(runs=runs,stdout=stdout,atomic=atomic,runtime=runtime,unused=unused),'13 boundary texts, 400 randomized strings, exact CPython output from real Rust debug/optimized')

if __name__=='__main__':main()
